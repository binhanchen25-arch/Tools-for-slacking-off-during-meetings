"""hymy's native macOS windows, session controls, and live caption display."""

import argparse
from datetime import datetime
import os
from pathlib import Path
from queue import Empty, Queue
import threading
import time

import AppKit as A
import objc
from Foundation import NSObject, NSProcessInfo, NSTimer

from history import HISTORY, History
from recognition import load_recognizer, run_capture, run_demo


def frame(x, y, width, height):
    return A.NSMakeRect(x, y, width, height)


def label(parent, bounds, text, size=13, weight=A.NSFontWeightRegular, color=None):
    item = A.NSTextField.labelWithString_(text)
    item.setFrame_(bounds)
    item.setFont_(A.NSFont.systemFontOfSize_weight_(size, weight))
    item.setTextColor_(color or A.NSColor.labelColor())
    parent.addSubview_(item)
    return item


def button(parent, bounds, title, action, target):
    item = A.NSButton.buttonWithTitle_target_action_(title, target, action)
    item.setFrame_(bounds)
    parent.addSubview_(item)
    return item


def scroll(parent, bounds, document):
    item = A.NSScrollView.alloc().initWithFrame_(bounds)
    item.setBorderType_(A.NSNoBorder)
    item.setHasVerticalScroller_(True)
    item.setAutohidesScrollers_(True)
    item.setDocumentView_(document)
    parent.addSubview_(item)
    return item


def timecode(seconds):
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"


class Controller(NSObject):
    def applicationDidFinishLaunching_(self, _notification):
        database = Path(os.environ.get("HYMY_HISTORY", str(HISTORY))).expanduser()
        self.history = History(database)
        self.events = Queue()
        self.stop_event = None
        self.close_when_stopped = False
        self.recognizer = None
        self.session_id = None
        self.selected_id = None
        self.sessions = []
        self.last_caption = ""
        self.partial = ""
        self.make_menu()
        self.make_main_window()
        self.make_overlay()
        self.refresh_history()
        self.timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            0.05, self, "processEvents:", None, True
        )
        self.showMain_(None)
        if self.auto_demo:
            self.demo_(None)

    @objc.python_method
    def make_menu(self):
        bar = A.NSMenu.alloc().init()
        app_menu = A.NSMenu.alloc().initWithTitle_("hymy")
        app_item = A.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("hymy", None, "")
        app_item.setSubmenu_(app_menu)
        bar.addItem_(app_item)
        app_menu.addItemWithTitle_action_keyEquivalent_("退出 hymy", "terminate:", "q")

        edit_menu = A.NSMenu.alloc().initWithTitle_("编辑")
        edit_item = A.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("编辑", None, "")
        edit_item.setSubmenu_(edit_menu)
        bar.addItem_(edit_item)
        edit_menu.addItemWithTitle_action_keyEquivalent_("复制", "copy:", "c")
        edit_menu.addItemWithTitle_action_keyEquivalent_("全选", "selectAll:", "a")

        window_menu = A.NSMenu.alloc().initWithTitle_("窗口")
        window_item = A.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("窗口", None, "")
        window_item.setSubmenu_(window_menu)
        bar.addItem_(window_item)
        main_item = window_menu.addItemWithTitle_action_keyEquivalent_("字幕与历史", "showMain:", "1")
        main_item.setTarget_(self)
        overlay_item = window_menu.addItemWithTitle_action_keyEquivalent_("显示或收起浮窗", "toggleOverlay:", "2")
        overlay_item.setTarget_(self)
        A.NSApplication.sharedApplication().setMainMenu_(bar)

    @objc.python_method
    def make_main_window(self):
        styles = A.NSWindowStyleMaskTitled | A.NSWindowStyleMaskClosable | A.NSWindowStyleMaskMiniaturizable
        self.window = A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            frame(0, 0, 834, 542), styles, A.NSBackingStoreBuffered, False
        )
        self.window.setTitle_("hymy")
        self.window.setDelegate_(self)
        self.window.setReleasedWhenClosed_(False)
        self.window.center()
        view = self.window.contentView()
        muted = A.NSColor.secondaryLabelColor()

        label(view, frame(27, 475, 360, 42), "实时字幕", 32, A.NSFontWeightSemibold)
        self.status = label(view, frame(28, 441, 778, 26), "等待开始", 14, color=muted)
        self.start_button = button(view, frame(22, 389, 132, 36), "开始采集", "toggleCapture:", self)
        self.start_button.setBezelColor_(A.NSColor.controlAccentColor())
        self.quiet = A.NSButton.checkboxWithTitle_target_action_("静音采集", self, "toggleQuiet:")
        self.quiet.setFrame_(frame(165, 393, 105, 28))
        self.quiet.setToolTip_("采集期间暂停扬声器播放，停止后恢复原来的播放行为。")
        view.addSubview_(self.quiet)
        self.overlay_button = button(view, frame(567, 389, 119, 36), "显示浮窗", "toggleOverlay:", self)
        self.demo_button = button(view, frame(688, 389, 124, 36), "体验字幕", "demo:", self)
        divider = A.NSBox.alloc().initWithFrame_(frame(27, 371, 780, 1))
        divider.setBoxType_(A.NSBoxSeparator)
        view.addSubview_(divider)

        label(view, frame(30, 322, 220, 29), "识别历史", 19, A.NSFontWeightSemibold)
        self.detail = label(view, frame(303, 322, 503, 29), "字幕记录", 19, A.NSFontWeightSemibold)

        self.table = A.NSTableView.alloc().initWithFrame_(frame(0, 0, 255, 284))
        column = A.NSTableColumn.alloc().initWithIdentifier_("session")
        column.setWidth_(251)
        self.table.addTableColumn_(column)
        self.table.setHeaderView_(None)
        self.table.setRowHeight_(37)
        self.table.setRowSizeStyle_(A.NSTableViewRowSizeStyleCustom)
        self.table.setDataSource_(self)
        self.table.setDelegate_(self)
        self.table.setBackgroundColor_(A.NSColor.clearColor())
        self.table.setUsesAlternatingRowBackgroundColors_(True)
        table_scroll = scroll(view, frame(26, 30, 252, 277), self.table)
        table_scroll.setDrawsBackground_(False)
        self.empty = label(view, frame(33, 263, 240, 23), "暂无记录", 13, color=muted)

        self.transcript = A.NSTextView.alloc().initWithFrame_(frame(0, 0, 504, 277))
        self.transcript.setEditable_(False)
        self.transcript.setSelectable_(True)
        self.transcript.setTextContainerInset_(A.NSMakeSize(10, 10))
        self.transcript.setVerticallyResizable_(True)
        self.transcript.setAutoresizingMask_(A.NSViewWidthSizable)
        self.transcript.textContainer().setWidthTracksTextView_(True)
        transcript_scroll = scroll(view, frame(300, 30, 507, 277), self.transcript)
        transcript_scroll.setBorderType_(A.NSBezelBorder)

    @objc.python_method
    def make_overlay(self):
        self.overlay = A.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            frame(0, 0, 760, 164),
            A.NSWindowStyleMaskBorderless | A.NSWindowStyleMaskNonactivatingPanel,
            A.NSBackingStoreBuffered, False
        )
        self.overlay.setOpaque_(False)
        self.overlay.setHasShadow_(True)
        self.overlay.setBackgroundColor_(A.NSColor.clearColor())
        self.overlay.setLevel_(A.NSFloatingWindowLevel)
        self.overlay.setHidesOnDeactivate_(False)
        self.overlay.setMovableByWindowBackground_(True)
        self.overlay.setCollectionBehavior_(
            A.NSWindowCollectionBehaviorCanJoinAllSpaces | A.NSWindowCollectionBehaviorFullScreenAuxiliary
        )
        panel = A.NSVisualEffectView.alloc().initWithFrame_(frame(0, 0, 760, 164))
        panel.setAppearance_(A.NSAppearance.appearanceNamed_(A.NSAppearanceNameDarkAqua))
        panel.setMaterial_(A.NSVisualEffectMaterialHUDWindow)
        panel.setBlendingMode_(A.NSVisualEffectBlendingModeBehindWindow)
        panel.setState_(A.NSVisualEffectStateActive)
        panel.setWantsLayer_(True)
        panel.layer().setCornerRadius_(22)
        panel.layer().setMasksToBounds_(True)
        self.overlay.setContentView_(panel)
        self.overlay_status = label(
            panel, frame(25, 127, 530, 21), "hymy · 实时字幕", 12, A.NSFontWeightSemibold,
            A.NSColor.colorWithSRGBRed_green_blue_alpha_(0.64, 0.80, 1.0, 1.0)
        )
        self.overlay_stop = button(panel, frame(606, 123, 58, 28), "停止", "stop:", self)
        self.overlay_stop.setEnabled_(False)
        button(panel, frame(671, 123, 62, 28), "收起", "toggleOverlay:", self)
        self.previous_line = label(
            panel, frame(25, 96, 710, 25), "", 16, color=A.NSColor.colorWithWhite_alpha_(1.0, 0.55)
        )
        self.current_line = label(
            panel, frame(25, 13, 710, 80), "", 27, A.NSFontWeightSemibold, A.NSColor.whiteColor()
        )
        self.previous_line.setLineBreakMode_(A.NSLineBreakByTruncatingHead)
        self.current_line.setMaximumNumberOfLines_(2)
        self.current_line.setLineBreakMode_(A.NSLineBreakByTruncatingHead)
        for item in (self.previous_line, self.current_line):
            item.setAlignment_(A.NSTextAlignmentCenter)
        screen = self.window.screen() or A.NSScreen.mainScreen()
        area = screen.visibleFrame()
        self.overlay.setFrameOrigin_(
            A.NSMakePoint(area.origin.x + (area.size.width - 760) / 2, area.origin.y + 30)
        )
        self.render_caption()

    def showMain_(self, _sender):
        self.window.makeKeyAndOrderFront_(None)
        A.NSApplication.sharedApplication().activate()

    def applicationShouldHandleReopen_hasVisibleWindows_(self, _app, _visible):
        self.showMain_(None)
        return True

    def windowShouldClose_(self, _window):
        if self.stop_event is not None or self.overlay.isVisible():
            self.window.orderOut_(None)
        else:
            A.NSApplication.sharedApplication().terminate_(None)
        return False

    def applicationShouldTerminate_(self, _app):
        if self.stop_event is None:
            return A.NSTerminateNow
        self.close_when_stopped = True
        self.stop_(None)
        return A.NSTerminateLater

    def toggleOverlay_(self, _sender):
        self.show_overlay(not self.overlay.isVisible())

    @objc.python_method
    def show_overlay(self, visible):
        if visible:
            self.overlay.orderFrontRegardless()
        else:
            self.overlay.orderOut_(None)
        self.overlay_button.setTitle_("收起浮窗" if visible else "显示浮窗")

    def toggleQuiet_(self, _sender):
        if self.quiet.state() == A.NSControlStateValueOn:
            self.status.setStringValue_("静音采集已选中，开始后将暂停扬声器播放")
        else:
            self.status.setStringValue_("等待开始")

    @objc.python_method
    def set_status(self, title):
        self.status.setStringValue_(title)
        self.overlay_status.setStringValue_(f"hymy · {title}")

    def toggleCapture_(self, _sender):
        if self.stop_event is None:
            self.start("系统音频")
        else:
            self.stop_(None)

    def demo_(self, _sender):
        if self.stop_event is None:
            self.start("体验音频")

    @objc.python_method
    def start(self, source):
        self.source = source
        self.started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.started_tick = time.monotonic()
        self.session_id = None
        self.last_caption = ""
        self.partial = ""
        self.stop_event = threading.Event()
        silent = self.quiet.state() == A.NSControlStateValueOn and source == "系统音频"
        self.start_button.setTitle_("停止")
        self.overlay_stop.setEnabled_(True)
        self.demo_button.setEnabled_(False)
        self.quiet.setEnabled_(False)
        self.set_status("正在准备语音识别…")
        self.render_caption()
        self.show_overlay(True)
        threading.Thread(target=self.recognize, args=(source, self.stop_event, silent), daemon=True).start()

    def stop_(self, _sender):
        if self.stop_event is not None and not self.stop_event.is_set():
            self.stop_event.set()
            self.set_status("正在结束采集…")
            self.start_button.setEnabled_(False)
            self.overlay_stop.setEnabled_(False)

    @objc.python_method
    def recognize(self, source, stop, silent):
        def emit(kind, value):
            self.events.put((kind, value, int(time.monotonic() - self.started_tick)))

        try:
            if self.recognizer is None:
                self.recognizer = load_recognizer()
            if stop.is_set():
                return
            if source == "体验音频":
                run_demo(self.recognizer, emit, stop)
            else:
                run_capture(self.recognizer, emit, stop, silent)
        except Exception as error:
            emit("error", str(error))
        finally:
            emit("done", "")

    def processEvents_(self, _timer):
        while True:
            try:
                kind, value, elapsed = self.events.get_nowait()
            except Empty:
                return
            if kind == "ready" and not self.stop_event.is_set():
                self.set_status("正在识别体验音频" if self.source == "体验音频" else "采集中 · 等待系统声音")
            elif kind == "signal" and not self.stop_event.is_set():
                self.set_status("正在识别系统声音")
            elif kind == "partial":
                self.partial = value
                self.render_caption()
            elif kind == "final":
                follow = self.session_id is None or self.selected_id == self.session_id
                self.last_caption = value
                self.partial = ""
                self.render_caption()
                try:
                    self.session_id = self.history.add(
                        self.session_id, self.started_at, self.source, elapsed, value
                    )
                    if follow:
                        self.selected_id = self.session_id
                    self.refresh_history()
                except Exception as error:
                    self.set_status(f"保存记录失败 · {error}")
            elif kind == "error":
                self.set_status(value)
            elif kind == "done":
                was_stopped = self.stop_event.is_set()
                self.stop_event = None
                self.start_button.setTitle_("开始采集")
                self.start_button.setEnabled_(True)
                self.demo_button.setEnabled_(True)
                self.overlay_stop.setEnabled_(False)
                self.quiet.setEnabled_(True)
                status = self.status.stringValue()
                if was_stopped or status in ("正在识别体验音频", "正在准备语音识别…"):
                    self.set_status("体验完成" if not was_stopped else "已停止")
                self.render_caption()
                if self.close_when_stopped:
                    A.NSApplication.sharedApplication().replyToApplicationShouldTerminate_(True)

    @objc.python_method
    def render_caption(self):
        self.previous_line.setStringValue_(self.last_caption if self.partial else "")
        placeholder = "等待语音…" if self.stop_event is not None else "字幕浮窗"
        self.current_line.setStringValue_(self.partial or self.last_caption or placeholder)

    @objc.python_method
    def refresh_history(self):
        self.sessions = self.history.sessions()
        self.empty.setHidden_(bool(self.sessions))
        selected = next((i for i, row in enumerate(self.sessions) if row[0] == self.selected_id), 0)
        selected_id = self.sessions[selected][0] if self.sessions else None
        self.table.reloadData()
        self.selected_id = selected_id
        if selected_id is not None:
            indices = A.NSIndexSet.indexSetWithIndex_(selected)
            self.table.selectRowIndexes_byExtendingSelection_(indices, False)
        self.render_history()

    def numberOfRowsInTableView_(self, _table):
        return len(self.sessions)

    def tableView_objectValueForTableColumn_row_(self, _table, _column, row):
        _id, date, source, count = self.sessions[row]
        return f"  {date[:16]}   {source} · {count}"

    def tableViewSelectionDidChange_(self, _notification):
        row = self.table.selectedRow()
        if 0 <= row < len(self.sessions):
            self.selected_id = self.sessions[row][0]
            self.render_history()

    @objc.python_method
    def render_history(self):
        if self.selected_id is None:
            self.detail.setStringValue_("字幕记录")
            self.transcript.setString_("开始采集或体验字幕后，识别出的句子会显示在这里。")
        else:
            _, date, source, _ = next(row for row in self.sessions if row[0] == self.selected_id)
            self.detail.setStringValue_(f"{source}  ·  {date[:16]}")
            self.transcript.setString_("\n\n".join(
                f"{timecode(offset)}   {caption}" for offset, caption in self.history.captions(self.selected_id)
            ))
        self.transcript.setFont_(A.NSFont.systemFontOfSize_(15))
        self.transcript.setTextColor_(A.NSColor.textColor())
        if self.stop_event is not None and self.selected_id is not None and self.selected_id == self.session_id:
            self.transcript.scrollRangeToVisible_((self.transcript.textStorage().length(), 0))


def main():
    args = argparse.ArgumentParser(description="hymy 中文实时字幕")
    options = args.add_mutually_exclusive_group()
    options.add_argument("--check", action="store_true", help="离线识别一段公开样例并输出文字")
    options.add_argument("--demo", action="store_true", help="启动后自动体验字幕")
    parsed = args.parse_args()
    if parsed.check:
        transcripts = []
        run_demo(
            load_recognizer(),
            lambda kind, value: transcripts.append(value) if kind == "final" else None,
            threading.Event(),
            realtime=False,
        )
        if not transcripts:
            raise SystemExit("体验音频未识别出文字")
        print("\n".join(transcripts))
        return
    NSProcessInfo.processInfo().setProcessName_("hymy")
    app = A.NSApplication.sharedApplication()
    app.setActivationPolicy_(A.NSApplicationActivationPolicyRegular)
    controller = Controller.alloc().init()
    controller.auto_demo = parsed.demo
    app.setDelegate_(controller)
    app.run()


if __name__ == "__main__":
    main()
