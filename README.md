# Light Tag บน Vercel

1. แตก zip แล้วอัปโหลดทั้งหมดขึ้น GitHub (public/ และ api/ ต้องอยู่ชั้นบนสุด)
2. vercel.com → Add New → Project → เลือก repo → Framework Preset: Other → Deploy
3. ในโปรเจกต์ไปที่ Storage → เพิ่ม Upstash Redis (เลือก region Singapore) → Connect กับโปรเจกต์
4. Deployments → Redeploy
5. เปิด https://ชื่อโปรเจกต์.vercel.app  แยกห้องได้ด้วย ?room=ชื่อห้อง (ใครมีลิงก์ก็เข้าได้)

ตัวแปรที่ใช้: KV_REST_API_URL + KV_REST_API_TOKEN
(หรือ UPSTASH_REDIS_REST_URL + UPSTASH_REDIS_REST_TOKEN)

โควตา: Upstash ฟรี 500,000 คำสั่ง/เดือน เกมใช้ราว 4 คำสั่งต่อคำขอ
4 คนเล่นพร้อมกันได้ประมาณ 3-4 ชั่วโมง/เดือน (2 คนราว 7 ชั่วโมง)

แมพ: "LOWPOLY | FPS | TDM | GAME | MAP by ResoForge" โดย Space_One (Sketchfab), CC BY 4.0
