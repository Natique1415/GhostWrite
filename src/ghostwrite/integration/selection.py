"""Read a single focused selection through Windows accessibility APIs."""

import comtypes
import win32gui
from comtypes import client


def automation():
    # PyInstaller includes the bindings generated at build time. A new source
    # installation can generate them from the local Windows type library.
    try:
        from comtypes.gen import UIAutomationClient as ui
    except ImportError:
        ui = client.GetModule("UIAutomationCore.dll")
    return client.CreateObject(ui.CUIAutomation, interface=ui.IUIAutomation), ui


def _read(target, pid):
    if win32gui.GetForegroundWindow() != target:
        return ""
    api, ui = automation()
    element = api.GetFocusedElement()
    if not element or element.CurrentProcessId != pid or element.CurrentIsPassword:
        return ""
    pattern = element.GetCurrentPattern(ui.UIA_TextPatternId)
    if not pattern:
        return ""
    ranges = pattern.QueryInterface(ui.IUIAutomationTextPattern).GetSelection()
    if not ranges or ranges.Length != 1:
        return ""
    text = ranges.GetElement(0).GetText(-1)
    if win32gui.GetForegroundWindow() != target or not api.CompareElements(element, api.GetFocusedElement()):
        return ""
    return text or ""


def selected_text(target, pid):
    # Called on the capture thread. Release interface references before COM.
    comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    try:
        return _read(target, pid)
    finally:
        comtypes.CoUninitialize()
