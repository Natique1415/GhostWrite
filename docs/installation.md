# Windows installation

Use Windows x64. GhostWrite was tested on Windows 11. The standalone app is unsigned and runs under your normal user account.

1. Obtain the Windows ZIP and SHA256SUMS.txt from a trusted source. Compare the digest from the command below with the matching ZIP entry before extracting. Stop if the values differ.
2. Extract the ZIP and open GhostWrite.exe. If Windows or your organization's policy blocks it, use the reviewed source build or contact your administrator.
3. Choose Fast for a 398 MB first download. Wait for verification and warm-up. The app stays in the system tray.
4. Select “She dont know where the keys are.” in a text editor. Press Ctrl+Alt+G, enter /fix and press Enter. Review the result, press Ctrl+Enter and paste it into the editor.

```powershell
Get-FileHash .\GhostWrite-1.0.1-windows-x64.zip -Algorithm SHA256
```

## Troubleshooting

| Symptom | Action |
| --- | --- |
| No main window | Check the tray and hidden icons. Quit the old instance before launching an updated EXE. |
| Shortcut unavailable | Open tray Preferences, choose another letter and retry startup. |
| Capture fails | Select text in a normal, non-elevated editor. Some apps block copy. If prompted, type or paste into the manual editor. |
| Download interrupted | Check free disk space and retry. Partial downloads resume if the server allows it. |
| Model switch pending | Quit and reopen the app. If the new model fails, check the previous model is still cached. |
| Draft too long | Shorten the selection or retry instruction. The context includes both input and output. |
| First response is slow | Choose Fast and close CPU-intensive apps. Loading and verification are separate from generation. |

Quit from the tray before uninstalling. Remove the extracted folder. To reclaim model space or erase preferences, remove the files you no longer need from %APPDATA%\GhostWrite. Diagnostic logs are in %LOCALAPPDATA%\GhostWrite.
