import CoreAudio
import Darwin
import Foundation

private struct CaptureError: LocalizedError {
    var message: String
    var errorDescription: String? { message }
}

private func check(_ status: OSStatus, _ operation: String) throws {
    guard status == noErr else {
        throw CaptureError(message: "\(operation)失败（Core Audio \(status)）")
    }
}

private func capture(silent: Bool) throws {
    let tap = CATapDescription(monoGlobalTapButExcludeProcesses: [])
    tap.name = "hymy 系统音频"
    tap.isPrivate = true
    tap.muteBehavior = silent ? .mutedWhenTapped : .unmuted

    var tapID = AudioObjectID(kAudioObjectUnknown)
    try check(AudioHardwareCreateProcessTap(tap, &tapID), "创建系统音频采集")
    defer { AudioHardwareDestroyProcessTap(tapID) }

    var address = AudioObjectPropertyAddress(
        mSelector: kAudioTapPropertyFormat,
        mScope: kAudioObjectPropertyScopeGlobal,
        mElement: kAudioObjectPropertyElementMain
    )
    var format = AudioStreamBasicDescription()
    var size = UInt32(MemoryLayout.size(ofValue: format))
    try check(AudioObjectGetPropertyData(tapID, &address, 0, nil, &size, &format), "读取音频格式")
    guard format.mFormatID == kAudioFormatLinearPCM,
          format.mChannelsPerFrame == 1, format.mBytesPerFrame == 4,
          format.mFormatFlags & kAudioFormatFlagIsFloat != 0,
          format.mFormatFlags & kAudioFormatFlagIsBigEndian == 0,
          format.mSampleRate.isFinite, format.mSampleRate > 0 else {
        throw CaptureError(message: "系统返回了不支持的音频格式")
    }

    let properties: [String: Any] = [
        kAudioAggregateDeviceNameKey: "hymy 系统音频",
        kAudioAggregateDeviceUIDKey: UUID().uuidString,
        kAudioAggregateDeviceIsPrivateKey: true,
        kAudioAggregateDeviceTapAutoStartKey: true,
        kAudioAggregateDeviceTapListKey: [
            [kAudioSubTapUIDKey: tap.uuid.uuidString, kAudioSubTapDriftCompensationKey: true]
        ]
    ]
    var device = AudioObjectID(kAudioObjectUnknown)
    try check(AudioHardwareCreateAggregateDevice(properties as CFDictionary, &device), "打开系统音频流")
    defer { AudioHardwareDestroyAggregateDevice(device) }

    signal(SIGPIPE, SIG_IGN)
    let header = Data("HYM1 \(format.mSampleRate)\n".utf8)
    try FileHandle.standardOutput.write(contentsOf: header)
    guard fcntl(STDOUT_FILENO, F_SETFL, O_NONBLOCK) == 0 else {
        throw CaptureError(message: "无法设置音频传输")
    }

    var ioProc: AudioDeviceIOProcID?
    try check(AudioDeviceCreateIOProcIDWithBlock(&ioProc, device, nil) {
        _, input, _, _, _ in
        let buffer = input.pointee.mBuffers
        guard let data = buffer.mData else { return }
        let size = Int(buffer.mDataByteSize)
        var offset = 0
        // Keep each write atomic. Drop unread samples rather than block Core Audio.
        while offset < size {
            let count = min(512, size - offset)
            guard write(STDOUT_FILENO, data.advanced(by: offset), count) == count else { break }
            offset += count
        }
    }, "连接系统音频采集")
    guard let ioProc else {
        throw CaptureError(message: "Core Audio 未返回音频回调")
    }
    defer { AudioDeviceDestroyIOProcID(device, ioProc) }

    try check(AudioDeviceStart(device, ioProc), "启动采集，请检查系统音频录制权限")
    defer { AudioDeviceStop(device, ioProc) }

    var byte: UInt8 = 0
    _ = read(STDIN_FILENO, &byte, 1)
}

private func launchPython() throws {
    let bundle = Bundle.main.bundleURL
    let project = bundle.deletingLastPathComponent()
    let python = project.appendingPathComponent(".venv/bin/python")
    let entry = project.appendingPathComponent("hymy.py")
    let helper = Bundle.main.executableURL!

    let task = Process()
    task.executableURL = python
    task.arguments = [entry.path]
    task.currentDirectoryURL = project
    var environment = ProcessInfo.processInfo.environment
    environment["HYMY_CAPTURE"] = helper.path
    task.environment = environment
    try task.run()
    task.waitUntilExit()
    exit(task.terminationStatus)
}

do {
    if CommandLine.arguments.contains("--capture") {
        try capture(silent: CommandLine.arguments.contains("--silent"))
    } else {
        try launchPython()
    }
} catch {
    FileHandle.standardError.write(Data("\(error.localizedDescription)\n".utf8))
    exit(1)
}
