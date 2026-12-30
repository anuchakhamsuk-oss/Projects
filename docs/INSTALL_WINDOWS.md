# ติดตั้ง Revenue OS บน Windows

[English below](#install-revenue-os-on-windows)

Revenue OS ทำงานอยู่ในคอมพิวเตอร์ของคุณเอง ข้อมูลทั้งหมดเก็บไว้ในเครื่อง เปิดใช้งานผ่านเบราว์เซอร์หรือแอปเดสก์ท็อป ไม่ต้องใช้สิทธิ์ผู้ดูแลระบบ

> **ทดสอบแล้วแค่ไหน:** ติดตั้งและเปิดหน้าแรกได้แล้วบนเครื่อง Windows จริงหนึ่งเครื่อง ส่วนอื่นและการ์ดจอ AMD RX 6600 ยังไม่ได้ทดสอบ ดูรายละเอียดที่ [สถานะการทดสอบ](#สถานะการทดสอบ)

## สิ่งที่ต้องมี

- Windows 10 หรือ 11 แบบ 64 บิต
- **Python 3.11 ขึ้นไป** จาก python.org หรือคำสั่งด้านล่าง ใช้ Python จาก Microsoft Store ไม่ได้ เพราะจะทำให้ไฟล์ข้อมูลไปอยู่ผิดที่
- **Node.js 20 ขึ้นไป** ใช้ตอนติดตั้งและอัปเดตเท่านั้น
- **ffmpeg** ไม่บังคับ ถ้าไม่มีจะสร้างและตรวจวิดีโอไม่ได้ ส่วนอื่นใช้ได้ตามปกติ

ตัวติดตั้งจะไม่ลงโปรแกรมเหล่านี้ให้เอง เปิด PowerShell แล้วรันเฉพาะตัวที่ยังไม่มี

```powershell
winget install -e --id Python.Python.3.13
winget install -e --id OpenJS.NodeJS.LTS
winget install -e --id Gyan.FFmpeg
```

เสร็จแล้วปิด PowerShell และเปิดใหม่ ถ้าลง ffmpeg ให้ออกจากระบบ Windows แล้วเข้าใหม่หนึ่งครั้ง

## ติดตั้ง

1. ดาวน์โหลดโปรเจกต์นี้ (ปุ่ม Code > Download ZIP) แล้วแตกไฟล์
2. เปิดโฟลเดอร์ที่แตกไว้ คลิกช่องที่อยู่ด้านบน พิมพ์ `powershell` แล้วกด Enter
3. รันคำสั่งนี้ ต้องต่ออินเทอร์เน็ต และอาจใช้เวลาหลายนาที

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1
```

ตัวเลือกเสริม: `-NoStartup` ไม่ต้องเปิดเองตอนเข้าสู่ระบบ, `-NoStart` ติดตั้งแล้วยังไม่เปิด, `-InstallDir "D:\Apps\RevenueOS"` เปลี่ยนที่ติดตั้ง

| อะไร | อยู่ที่ไหน |
|---|---|
| โปรแกรม | `%LOCALAPPDATA%\Programs\RevenueOS` |
| ข้อมูลของคุณ | `%LOCALAPPDATA%\RevenueOS` |
| ไฟล์บันทึกการทำงาน | `%LOCALAPPDATA%\RevenueOS\logs` |

## ใช้งานทุกวัน

เปิดเมนู Start แล้วเลือก **Revenue OS Dashboard** หรือเปิด <http://127.0.0.1:8765/> ในเบราว์เซอร์

ระบบเบื้องหลังจะเริ่มเองหลังจากคุณ **เข้าสู่ระบบ Windows** ถ้าเปิดเครื่องแล้วค้างอยู่หน้าใส่รหัส ระบบจะยังไม่ทำงาน และจะหยุดเมื่อเครื่องปิด พักเครื่อง หรือคุณออกจากระบบ การปิดหน้าต่างหรือเบราว์เซอร์ไม่ทำให้ระบบหยุด

### แอปเดสก์ท็อป (ไม่บังคับ)

แอปนี้เป็นหน้าต่างสำหรับเปิดแดชบอร์ด ต้องติดตั้งระบบหลักด้านบนก่อน ตัวติดตั้งได้จากหน้า GitHub Actions ชื่อ "Desktop installer" ยังไม่ได้เซ็นรับรอง Windows SmartScreen จึงอาจเตือน เมื่อติดตั้งแล้ว ทางลัดในเมนู Start จะเปิดแอปแทนเบราว์เซอร์

## คำสั่งที่ใช้บ่อย

เปิด PowerShell แล้วรันบรรทัดนี้ก่อนหนึ่งครั้งในแต่ละหน้าต่าง มีผลเฉพาะหน้าต่างนั้น

```powershell
Set-ExecutionPolicy -Scope Process Bypass -Force; cd "$env:LOCALAPPDATA\Programs\RevenueOS\scripts"
```

| ต้องการ | คำสั่ง |
|---|---|
| ดูสถานะ | `.\status.ps1` |
| หยุด | `.\stop.ps1` |
| เริ่ม | `.\start.ps1` |
| สำรองข้อมูล | `.\backup.ps1` |
| ดูรายการไฟล์สำรอง | `.\restore.ps1` |
| กู้คืนข้อมูล | `.\restore.ps1 -File ชื่อไฟล์.db` |
| เลิกเปิดเองตอนเข้าสู่ระบบ | `.\unregister-startup.ps1` |
| กลับมาเปิดเองตอนเข้าสู่ระบบ | `.\register-startup.ps1` |

## อัปเดต

ดาวน์โหลดเวอร์ชันใหม่ แตกไฟล์ แล้วรัน `install.ps1` จากโฟลเดอร์ใหม่ ตัวติดตั้งจะหยุดระบบ สำรองฐานข้อมูล ติดตั้ง แล้วเปิดให้ใหม่ ถ้าใช้ `-InstallDir` หรือ `-NoStartup` ตอนติดตั้งครั้งแรก ให้ใส่เหมือนเดิมทุกครั้ง

## สำรองและกู้คืน

ไฟล์สำรองอยู่ใน `%LOCALAPPDATA%\RevenueOS\backups` ซึ่งอยู่ในเครื่องเดียวกัน ควรคัดลอกไปไว้ไดรฟ์อื่นด้วย ไฟล์สำรองมีเฉพาะฐานข้อมูล ไม่รวมรูป วิดีโอ และรหัสหรือโทเคนที่บันทึกไว้

ก่อนกู้คืน ระบบจะถามยืนยันและสำรองข้อมูลปัจจุบันไว้ให้ก่อน

## ถอนการติดตั้ง

```powershell
.\uninstall.ps1               # ลบโปรแกรม เก็บข้อมูลไว้
.\uninstall.ps1 -RemoveData   # ลบข้อมูลและไฟล์สำรองทั้งหมดด้วย ต้องพิมพ์ DELETE เพื่อยืนยัน
```

แอปเดสก์ท็อปให้ถอนใน Settings > Apps รหัสหรือโทเคนที่เคยบันทึกไว้จะยังอยู่ใน Windows Credential Manager ลบเองได้จากที่นั่น

## แก้ปัญหา

| อาการ | วิธีแก้ |
|---|---|
| "running scripts is disabled" | ใช้คำสั่งที่มี `-ExecutionPolicy Bypass` ตามตัวอย่างด้านบน |
| ไม่พบ Python หรือ Node.js | ติดตั้งตามคำสั่ง winget แล้วเปิด PowerShell ใหม่ |
| แดชบอร์ดไม่ขึ้น | รัน `.\status.ps1` แล้ว `.\start.ps1` ถ้ายังไม่ได้ให้ดูไฟล์ใน `logs` |
| พอร์ต 8765 มีโปรแกรมอื่นใช้อยู่ | หาโปรแกรมนั้นด้วย `Get-NetTCPConnection -LocalPort 8765` แล้วปิด |
| สร้างวิดีโอไม่ได้ | ติดตั้ง ffmpeg ออกจากระบบ Windows แล้วเข้าใหม่ |
| ตรวจสภาพระบบทั้งหมด | `..\venv\Scripts\python.exe -m revenue_os doctor` |

### ให้เริ่มก่อนเข้าสู่ระบบ (ขั้นสูง)

เปิด PowerShell แบบ "Run as administrator" ด้วยผู้ใช้เดิม แล้วรัน `.\register-startup.ps1 -AtStartup` ระบบจะเริ่มพร้อม Windows แต่ในโหมดนี้ Windows ไม่ให้อ่าน Credential Manager ฟีเจอร์ที่ต้องใช้รหัสหรือโทเคนที่บันทึกไว้จึงจะไม่ทำงาน แนะนำให้ใช้แบบปกติ การเปลี่ยนกลับต้องรัน `.\register-startup.ps1` ในหน้าต่างผู้ดูแลระบบเช่นกัน

## สถานะการทดสอบ

- **เครื่อง Windows จริง:** ติดตั้งและเปิดหน้าแรกได้หนึ่งเครื่อง ยังไม่ได้ทดสอบการเปิดเองตอนเข้าสู่ระบบ อัปเดต สำรอง และกู้คืน
- **AMD RX 6600:** ยังไม่ได้ทดสอบ
- **สคริปต์ติดตั้ง:** ตรวจไวยากรณ์และจำลองขั้นตอนบน Linux แล้ว โดยใช้ตัวแทนของ Task Scheduler ชุดทดสอบบน Windows ของ GitHub Actions เขียนไว้แล้ว ดูผลล่าสุดได้ที่แท็บ Actions
- **แอปเดสก์ท็อป:** เปิดใช้งานและทดสอบบน Linux แล้ว ตัวติดตั้ง Windows สร้างได้ แต่ยังไม่เคยเปิดบน Windows

---

# Install Revenue OS on Windows

Revenue OS runs on your own computer and keeps all of its data there. You use it in a browser or in the desktop app. Administrator rights are not needed.

> **How far this is tested:** it installed and opened on one physical Windows PC. The rest, and the AMD RX 6600, are untested. See [Test status](#test-status).

## What you need

- 64-bit Windows 10 or 11
- **Python 3.11 or newer** from python.org or the command below. Python from the Microsoft Store does not work, because it puts the data files in the wrong place.
- **Node.js 20 or newer**, used only while installing and updating.
- **ffmpeg**, optional. Without it, videos cannot be made or checked. Everything else works.

The installer never installs these for you. Open PowerShell and run only the lines you need:

```powershell
winget install -e --id Python.Python.3.13
winget install -e --id OpenJS.NodeJS.LTS
winget install -e --id Gyan.FFmpeg
```

Then close PowerShell and open it again. After installing ffmpeg, sign out of Windows and back in once.

## Install

1. Download this project (Code > Download ZIP) and extract it.
2. Open the extracted folder, click the address bar, type `powershell` and press Enter.
3. Run the command below. It needs the internet and can take several minutes.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1
```

Options: `-NoStartup` does not start it at sign-in, `-NoStart` installs without opening it, `-InstallDir "D:\Apps\RevenueOS"` changes the program folder.

| What | Where |
|---|---|
| Program | `%LOCALAPPDATA%\Programs\RevenueOS` |
| Your data | `%LOCALAPPDATA%\RevenueOS` |
| Logs | `%LOCALAPPDATA%\RevenueOS\logs` |

## Daily use

Open the Start menu and choose **Revenue OS Dashboard**, or open <http://127.0.0.1:8765/> in a browser.

The background system starts after you **sign in to Windows**. It does not run while the PC waits at the sign-in screen, and it stops when the PC is off, asleep, or you sign out. Closing the window or browser does not stop it.

### Desktop app (optional)

The app is a window for the dashboard, so install the main system above first. Its installer comes from the "Desktop installer" run in GitHub Actions. It is not code-signed, so Windows SmartScreen may warn you. Once it is installed, the Start menu shortcut opens the app instead of the browser.

## Common commands

Open PowerShell and run this line once per window. It affects only that window.

```powershell
Set-ExecutionPolicy -Scope Process Bypass -Force; cd "$env:LOCALAPPDATA\Programs\RevenueOS\scripts"
```

| To | Run |
|---|---|
| See the status | `.\status.ps1` |
| Stop | `.\stop.ps1` |
| Start | `.\start.ps1` |
| Back up | `.\backup.ps1` |
| List backups | `.\restore.ps1` |
| Restore | `.\restore.ps1 -File name.db` |
| Stop starting at sign-in | `.\unregister-startup.ps1` |
| Start at sign-in again | `.\register-startup.ps1` |

## Update

Download the new version, extract it, and run `install.ps1` from the new folder. It stops the system, backs up the database, installs, and starts again. If you first installed with `-InstallDir` or `-NoStartup`, use the same options every time.

## Back up and restore

Backups are saved in `%LOCALAPPDATA%\RevenueOS\backups`, on the same computer, so copy them to another drive too. They contain the database only, not images, videos, or saved keys and tokens.

A restore asks for confirmation and saves your current data first.

## Uninstall

```powershell
.\uninstall.ps1               # removes the program, keeps your data
.\uninstall.ps1 -RemoveData   # also deletes all data and backups; you must type DELETE
```

Remove the desktop app in Settings > Apps. Saved keys and tokens stay in Windows Credential Manager, where you can delete them.

## Troubleshooting

| Problem | What to do |
|---|---|
| "running scripts is disabled" | Use the commands with `-ExecutionPolicy Bypass` as shown above. |
| Python or Node.js not found | Install it with winget, then open a new PowerShell window. |
| The dashboard does not open | Run `.\status.ps1`, then `.\start.ps1`. If that fails, look in `logs`. |
| Another program uses port 8765 | Find it with `Get-NetTCPConnection -LocalPort 8765` and close it. |
| Videos cannot be made | Install ffmpeg, sign out of Windows and back in. |
| Check everything | `..\venv\Scripts\python.exe -m revenue_os doctor` |

### Start before sign-in (advanced)

Open PowerShell with "Run as administrator", as the same user, and run `.\register-startup.ps1 -AtStartup`. The system then starts with Windows, but Windows does not let it read Credential Manager in this mode, so features that need a saved key or token will not work. The normal mode is recommended. Switching back also needs the administrator window: run `.\register-startup.ps1`.

## Test status

- **Physical Windows PC and AMD RX 6600:** not tested.
- **Install scripts:** syntax-checked, and their steps simulated on Linux with a stand-in for Task Scheduler. A Windows test on GitHub Actions is written; the Actions tab shows its latest result.
- **Desktop app:** run and tested on Linux. The Windows installer builds, but it has never been opened on Windows.
