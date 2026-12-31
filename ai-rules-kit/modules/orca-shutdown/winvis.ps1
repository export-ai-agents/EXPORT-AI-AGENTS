#Requires -Version 5.1
# Visible top windows by process (Win32 EnumWindows).
# "A window is open" = any visible window of the process (also a minimized one, a dialog, a service one). Closing with the cross (for tests) only for the main windows.
if (-not ('WinVis' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public static class WinVis {
    delegate bool EnumProc(IntPtr h, IntPtr l);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr l);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h, uint cmd);
    [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h, int idx);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
    const uint GW_OWNER = 4; const int GWL_EXSTYLE = -20; const int WS_EX_TOOLWINDOW = 0x80; const uint WM_CLOSE = 0x10;

    static List<IntPtr> Top(HashSet<uint> pids) {
        var res = new List<IntPtr>();
        EnumWindows((h, l) => {
            uint pid; GetWindowThreadProcessId(h, out pid);
            if (!pids.Contains(pid)) return true;
            if (!IsWindowVisible(h)) return true;
            if (GetWindow(h, GW_OWNER) != IntPtr.Zero) return true;
            if ((GetWindowLong(h, GWL_EXSTYLE) & WS_EX_TOOLWINDOW) != 0) return true;
            res.Add(h); return true;
        }, IntPtr.Zero);
        return res;
    }
    // Any visible window of the process (with dialogs and service windows) means the app is open.
    // Checked 20.12.2026: Claude and ChatGPT have no visible windows at all in the background.
    public static int[] VisiblePids(int[] ids) {
        var set = new HashSet<uint>(); foreach (var i in ids) set.Add((uint)i);
        var outp = new HashSet<int>();
        EnumWindows((h, l) => {
            uint pid; GetWindowThreadProcessId(h, out pid);
            if (set.Contains(pid) && IsWindowVisible(h)) outp.Add((int)pid);
            return true;
        }, IntPtr.Zero);
        var a = new int[outp.Count]; outp.CopyTo(a); return a;
    }
    public static int CloseTopWindows(int pid) {
        var set = new HashSet<uint>(); set.Add((uint)pid); int n = 0;
        foreach (var h in Top(set)) { PostMessage(h, WM_CLOSE, IntPtr.Zero, IntPtr.Zero); n++; }
        return n;
    }
}
'@
}
function Get-VisibleWindowPids([int[]]$Ids) {
    if (-not $Ids -or $Ids.Count -eq 0) { return @() }
    # Without a comma: an empty result has to give the caller @(), not an array of one empty array.
    [WinVis]::VisiblePids($Ids)
}
