# Android PWA Access

1. Connect the Android device and laptop to the same trusted Wi-Fi network.
2. In PowerShell, run `.\scripts\start_app.ps1 -Lan`.
3. Note the temporary LAN access token displayed in PowerShell.
4. Find the laptop IPv4 address with `ipconfig`.
5. Open `http://LAPTOP_IP:8000` on Android.
6. Enter the temporary access token in the PWA.
7. Use the browser menu to install the PWA.

The token is stored only in browser `sessionStorage`, is removed when the tab
session ends, and is not written to the project database. LAN mode does not make
this application suitable for public Internet deployment.
