# คู่มือใช้งาน Revenue OS

[English below](#user-guide)

## วันแรก

1. เปิด <http://127.0.0.1:8765/> แล้วตั้งรหัสผ่าน
2. กด **ตัวอย่าง** ที่มุมบนเพื่อลองเล่นกับข้อมูลสมมติ แล้วกด **ข้อมูลจริง** เพื่อกลับ ข้อมูลสองชุดไม่ปนกัน
3. **บัญชีทั้งหมด > นำเข้า** ดาวน์โหลดแบบฟอร์ม CSV ใส่ช่อง เพจ และร้านที่มีอยู่ (ช่อง YouTube ใช้ Channel ID ที่ขึ้นต้นด้วย UC) ใช้อีเมลเดียวกันหลายบัญชีได้
4. เปิดแต่ละบัญชี ใส่หัวข้อที่ทำและเวลาโพสต์ แล้วเปิด **อนุญาตให้ตั้งคิวโพสต์** เฉพาะบัญชีที่ต้องการ
5. **กำไรและรายจ่าย** นำเข้าหรือบันทึกรายรับรายจ่ายที่มี

การเชื่อมต่อ API ไม่บังคับ ดูวิธีที่ [INTEGRATIONS.md](INTEGRATIONS.md)

## ทุกวัน

| ทำอะไร | ที่ไหน |
|---|---|
| ดูว่าควรทำอะไรก่อน | ภาพรวม > ควรทำต่อไป |
| อนุมัติหรือปฏิเสธสิ่งที่ระบบขอ | กระดิ่งมุมบน หรือ ระบบอัตโนมัติ |
| โพสต์ไฟล์ที่เตรียมไว้ แล้วกด "โพสต์แล้ว" | โรงงานคอนเทนต์ > คิวโพสต์ |
| ติดตามลูกค้าที่ถึงกำหนด | งานขายและลูกค้า |
| บันทึกเวลาทำงาน เพื่อดูกำไรต่อชั่วโมง | กำไรและรายจ่าย > บันทึกเวลา |

## ทำวิดีโอ

**โรงงานคอนเทนต์ > วิดีโอใหม่** ใส่หัวข้อและข้อเท็จจริงที่คุณรู้จริง ระบบเขียนสคริปต์จากข้อมูลนั้นเท่านั้น ส่วนที่ขาดจะขึ้น 【】 ให้เติมก่อน จากนั้นกด **เรนเดอร์** ผ่านการตรวจคุณภาพแล้วจึงกด **โพสต์** และรออนุมัติ

## ระบบปรับอะไรเองได้บ้าง

เฉพาะเวลาโพสต์ สัดส่วนหัวข้อ การแบ่งงานให้บัญชี และสถานะสินค้าแอฟฟิลิเอต เมื่อมีตัวเลขพอ ปรับทีละน้อย ตรวจผลเมื่อครบกำหนด และย้อนกลับเองถ้าแย่ลง ดูเหตุผลทุกครั้งได้ที่ **การตัดสินใจ** หรือปิดการปรับเองได้ที่หน้านั้น

## ให้ AI ช่วยทำงาน

**ตั้งค่า > การเชื่อมต่อ > เชื่อมต่อผู้ช่วย** เลือก Claude Code, ChatGPT/Codex หรือ Grok Build แล้วรันคำสั่งที่ได้หนึ่งครั้งใน PowerShell ผู้ช่วยอ่านตัวเลข ร่างสคริปต์ เรนเดอร์ และขออนุมัติโพสต์ได้ แต่คนกดอนุมัติคือคุณเท่านั้น ดูรายละเอียดที่ [INTEGRATIONS.md](INTEGRATIONS.md)

## สิ่งที่ควรรู้

- ระบบทำงานเฉพาะตอนเปิดเครื่องและเข้าสู่ระบบ Windows แล้ว ปิดเบราว์เซอร์ได้
- เป้ารายได้คือเป้าหมาย ไม่ใช่การรับประกัน ช่วงแรกระบบจะบอกว่า "หลักฐานยังไม่พอ" บ่อย เพราะยังไม่มีตัวเลขของคุณ
- ระบบไม่ส่งข้อความหาลูกค้าเอง ร่างให้แล้วคุณเป็นคนส่ง
- ลืมรหัสผ่าน: รัน `& "$env:LOCALAPPDATA\Programs\RevenueOS\venv\Scripts\python.exe" -m revenue_os reset-password`

---

# User guide

## First day

1. Open <http://127.0.0.1:8765/> and set a password.
2. Press **Demo** at the top to try made-up data, and **Real** to return. The two never mix.
3. **Accounts > Import**: download the CSV template and list the channels, pages and shops you already have (for YouTube, the Channel ID starting with UC). Many accounts may share one email.
4. Open each account, enter its topics and posting hours, and turn on **Allow posts to be queued** only where you want it.
5. **Profit & expenses**: import or record the money you already have.

Connecting APIs is optional: see [INTEGRATIONS.md](INTEGRATIONS.md).

## Every day

| To do | Where |
|---|---|
| See what matters first | Overview > Do next |
| Approve or reject requests | The bell, or Automation |
| Post prepared files, then press "It is posted" | Content factory > Posting queue |
| Follow up customers who are due | Sales & CRM |
| Log time, to see profit per hour | Profit & expenses > Log time |

## Make a video

**Content factory > New video**: enter a topic and facts you know to be true. The script uses only those; gaps are marked 【】 for you to fill. Then **Render**, and once the quality check passes, **Post** and approve.

## What it changes on its own

Only posting times, topic mix, work per account and affiliate product status, once there are enough numbers. Changes are small, reviewed after a set time and undone if results fall. Every reason is listed under **Decisions**, where you can also turn this off.

## Let an AI help

**Settings > Connections > Connect assistant**: choose Claude Code, ChatGPT/Codex or Grok Build, then run the command shown once in PowerShell. It can read figures, draft scripts, render and ask for approval to post. Only you can approve. See [INTEGRATIONS.md](INTEGRATIONS.md).

## Good to know

- It runs only while the PC is on and you are signed in to Windows. The browser can be closed.
- Revenue goals are targets, not guarantees. Early on you will often see "not enough evidence", because your own numbers do not exist yet.
- It never messages customers. It drafts; you send.
- Forgot the password: run `& "$env:LOCALAPPDATA\Programs\RevenueOS\venv\Scripts\python.exe" -m revenue_os reset-password`
