import os
import time
import requests
import urllib.parse
import re
import shutil  # ضفنا دي عشان نمسح ملفات الصور المؤقتة
from PIL import Image
from instagrapi import Client

class Colors:
    BLUE = '\033[94m'
    GREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'

SESSION_FILE = "session.txt"
PROCESSED_FILE = "processed_cmds.txt"

def banner():
    print(f"\n{Colors.BLUE}")
    print("="*55)
    print("   Instagram Self-Bot (MAX QUALITY STICKERS)")
    print("="*55 + f"{Colors.ENDC}")

def load_session():
    if os.path.exists(SESSION_FILE):
        with open(SESSION_FILE, "r") as f:
            return f.read().strip()
    return None

def load_processed_msgs():
    if os.path.exists(PROCESSED_FILE):
        with open(PROCESSED_FILE, "r") as f:
            return set(f.read().splitlines())
    return set()

def save_processed_msg(msg_id):
    with open(PROCESSED_FILE, "a") as f:
        f.write(f"{msg_id}\n")

def download_file(url, filename):
    response = requests.get(url)
    if response.status_code == 200:
        with open(filename, 'wb') as f:
            f.write(response.content)
        return filename
    return None

def start_bot(cl):
    my_user_id = str(cl.user_id)
    processed_msgs = load_processed_msgs()
    
    print(f"{Colors.GREEN}[+] Bot is ONLINE and listening directly to server...{Colors.ENDC}")
    print(f"[-] Commands: pp @user, toimage, togif")
    
    while True:
        try:
            params = {"visual_message_return_type": "unseen", "thread_message_limit": 5}
            res = cl.private_request("direct_v2/inbox/", params=params)
            
            threads = res.get("inbox", {}).get("threads", [])
            
            for thread in threads:
                items = thread.get("items", [])
                if not items:
                    continue
                    
                msg = items[0]
                msg_id = msg.get("item_id")
                sender_id = str(msg.get("user_id"))
                
                if sender_id == my_user_id and msg_id not in processed_msgs:
                    processed_msgs.add(msg_id)
                    save_processed_msg(msg_id)
                    
                    text = msg.get("text", "").strip().lower()
                    thread_id = thread.get("thread_id")
                    
                    if text:
                        print(f"{Colors.BOLD}[Radar] I saw your message: '{text}'{Colors.ENDC}")
                    
                    # ==========================================
                    # 1. أمر صورة البروفايل (pp)
                    # ==========================================
                    if "pp " in text:
                        target_username = text.split("pp ")[1].replace("@", "").replace(".", "").strip()
                        print(f"\n{Colors.BLUE}[*] Fetching MAX HD avatar for: {target_username}{Colors.ENDC}")
                        
                        try:
                            target_info = cl.user_info_by_username(target_username)
                            hd_url = str(getattr(target_info, 'profile_pic_url_hd', None) or getattr(target_info, 'profile_pic_url', None))
                            
                            if hd_url:
                                original_hd_url = re.sub(r'/(s|p)\d+x\d+/', '/', hd_url)
                                img_path = download_file(original_hd_url, f"{target_username}.jpg")
                                
                                if img_path:
                                    cl.direct_send_photo(img_path, thread_ids=[thread_id])
                                    os.remove(img_path)
                                    print(f"{Colors.GREEN}[+] FULL HD Avatar sent!{Colors.ENDC}")
                            else:
                                print(f"{Colors.FAIL}[X] Could not find picture URL for this user.{Colors.ENDC}")
                        except Exception as e:
                            print(f"{Colors.FAIL}[X] Failed to fetch user: {e}{Colors.ENDC}")

                    # ==========================================
                    # 2. أمر تحويل الستيكر (toimage / togif)
                    # ==========================================
                    elif "toimage" in text or "togif" in text:
                        print(f"\n{Colors.BLUE}[*] Extracting sticker media...{Colors.ENDC}")
                        
                        reply_info = msg.get("replied_to_message") or msg.get("replied_to_action", {}).get("message")
                        
                        if reply_info:
                            media_url = None
                            is_video = False
                            needs_ffmpeg = False
                            item_type = reply_info.get("item_type", "")
                            
                            if item_type == "generic_xma":
                                xma_list = reply_info.get("generic_xma", [])
                                if xma_list:
                                    media_url = xma_list[0].get("preview_url")
                                    playable = xma_list[0].get("playable_url")
                                    
                                    if "togif" in text:
                                        if playable:
                                            media_url = playable
                                            is_video = True
                                        else:
                                            needs_ffmpeg = True
                                            is_video = True
                                            
                            elif item_type == "sticker":
                                media_url = reply_info.get("sticker", {}).get("image_url")
                                
                            elif item_type == "animated_media":
                                if "togif" in text:
                                    media_url = reply_info.get("animated_media", {}).get("images", {}).get("fixed_height", {}).get("mp4")
                                    is_video = True
                                else:
                                    media_url = reply_info.get("animated_media", {}).get("images", {}).get("fixed_height", {}).get("url")
                                    
                            if media_url:
                                print("[-] Downloading media...")
                                file_ext = "webp" if needs_ffmpeg else ("mp4" if is_video else "jpg")
                                media_path = download_file(media_url, f"extracted.{file_ext}")
                                
                                if media_path:
                                    try:
                                        if needs_ffmpeg:
                                            print(f"{Colors.WARNING}[!] Extracting high-quality frames...{Colors.ENDC}")
                                            mp4_path = "converted_sticker.mp4"
                                            temp_dir = "temp_frames"
                                            os.makedirs(temp_dir, exist_ok=True)
                                            
                                            # فك الـ WebP لصور JPEG بأعلى جودة ممكنة 
                                            im = Image.open(media_path)
                                            durations = []
                                            frame_count = 0
                                            
                                            try:
                                                while True:
                                                    durations.append(im.info.get('duration', 100))
                                                    frame = im.convert("RGBA")
                                                    
                                                    # نعمل خلفية سودة عشان الفيديو ميطلعش فيه تشوهات (glitches)
                                                    bg = Image.new("RGB", frame.size, (0, 0, 0))
                                                    bg.paste(frame, mask=frame.split()[3])
                                                    
                                                    frame_path = os.path.join(temp_dir, f"frame_{frame_count:03d}.jpg")
                                                    bg.save(frame_path, "JPEG", quality=100)
                                                    
                                                    frame_count += 1
                                                    im.seek(im.tell() + 1)
                                            except EOFError:
                                                pass
                                                
                                            # حساب سرعة الستيكر الأصلية
                                            if durations and sum(durations) > 0:
                                                avg_duration = sum(durations) / len(durations)
                                                fps = int(1000.0 / avg_duration) if avg_duration > 0 else 15
                                            else:
                                                fps = 15
                                                
                                            print(f"{Colors.WARNING}[!] Encoding to MP4 (CRF 18 - Lossless)...{Colors.ENDC}")
                                            # استخدام crf 18 لضمان جودة سينمائية للفيديو
                                            ffmpeg_cmd = f'ffmpeg -y -v warning -framerate {fps} -i "{temp_dir}/frame_%03d.jpg" -vf "scale=trunc(iw/2)*2:trunc(ih/2)*2" -c:v libx264 -crf 18 -pix_fmt yuv420p "{mp4_path}"'
                                            os.system(ffmpeg_cmd)
                                            
                                            if os.path.exists(mp4_path) and os.path.getsize(mp4_path) > 0:
                                                cl.direct_send_video(mp4_path, thread_ids=[thread_id])
                                                print(f"{Colors.GREEN}[+] HD Animated Sticker sent back!{Colors.ENDC}")
                                            else:
                                                print(f"{Colors.FAIL}[X] FFmpeg conversion failed.{Colors.ENDC}")
                                                
                                            # تنظيف الفريمات والملفات المؤقتة
                                            if os.path.exists(temp_dir):
                                                shutil.rmtree(temp_dir)
                                            if os.path.exists(mp4_path):
                                                os.remove(mp4_path)
                                                
                                        else:
                                            # لو مش محتاج تحويل (ثابت أو mp4 جاهز)
                                            if is_video:
                                                cl.direct_send_video(media_path, thread_ids=[thread_id])
                                            else:
                                                cl.direct_send_photo(media_path, thread_ids=[thread_id])
                                            print(f"{Colors.GREEN}[+] Media sent back!{Colors.ENDC}")
                                            
                                    except Exception as e:
                                        print(f"{Colors.FAIL}[X] Upload failed: {e}{Colors.ENDC}")
                                    finally:
                                        if os.path.exists(media_path):
                                            os.remove(media_path)
                            else:
                                print(f"{Colors.WARNING}[!] Couldn't find a direct link for this sticker.{Colors.ENDC}")
                        else:
                            print(f"{Colors.WARNING}[!] You didn't reply to a valid message.{Colors.ENDC}")

        except Exception as e:
            pass
            
        time.sleep(3) 

def main():
    banner()
    session_id = load_session()
    
    if not session_id:
        print(f"{Colors.FAIL}[!] session.txt not found! Put your session in a file named session.txt first.{Colors.ENDC}")
        return
        
    print(f"{Colors.BLUE}[*] Connecting via saved session...{Colors.ENDC}")
    cl = Client()
    
    try:
        cl.login_by_sessionid(urllib.parse.unquote(session_id))
        print(f"{Colors.GREEN}[+] Authenticated!{Colors.ENDC}")
        start_bot(cl)
    except Exception as e:
        print(f"{Colors.FAIL}[!] Session Error: {e}{Colors.ENDC}")

if __name__ == "__main__":
    main()
