# Visual QC captures on Windows (DPI virtualization)

General rule for any visual QC capture of a game or app under test.

- Windows display scaling (e.g. 125%) virtualizes the surface handed to
  DPI-unaware processes. A PowerShell `CopyFromScreen` capture then returns
  physical / scale (1920x1080 @125% -> 1536x864), and window-rect APIs
  (GetWindowRect, WorkingArea) report virtualized pixels in the same space.
  That space is self-consistent, so captures taken WITHIN it compare fine
  against each other — but anything measured there must never be compared
  against physical-pixel assumptions or another session's view.
- Symptoms of a virtualized capture: capture size != panel resolution; a
  "full screen" shot with NO taskbar in it; window bottoms appearing cut off
  when the owner sees them whole. 1536x864 == 1920x1080 / 1.25 is the tell for
  125% scaling.
- Fix in the capture script, first line after Add-Type:

      Add-Type -Namespace W -Name Dpi -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr value);'
      [W.Dpi]::SetProcessDpiAwarenessContext([IntPtr]-4) | Out-Null   # PER_MONITOR_AWARE_V2

  After this, VirtualScreen/CopyFromScreen return true physical pixels.
- Hierarchy of evidence: the owner's eyes on the live monitor outrank every
  capture. Use captures for structural facts (window title text, whether a
  line/namebox renders at all, process state); do NOT adjudicate pixel geometry
  (scrolling, clipping, letterbox size) from a capture unless the capture
  script is DPI-aware AND the capture size equals the panel resolution.