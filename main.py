"""
تطبيق تحميل فيديوهات اليوتيوب للأندرويد باستخدام Flet
YouTube Downloader App for Android using Flet
"""

import flet as ft
import os
import re
import threading
import subprocess
import json
from pathlib import Path
from datetime import datetime, timedelta
import traceback

class YouTubeDownloaderAndroid:
    """فئة معالجة التحميل من اليوتيوب للأندرويد"""
    
    def __init__(self):
        try:
            # المسار للأندرويد
            from android.storage import primary_external_storage_path
            base_path = primary_external_storage_path()
        except ImportError:
            # للاختبار على سطح المكتب
            base_path = str(Path.home())
        
        self.download_path = os.path.join(base_path, "YouTube_Downloads")
        self.ensure_download_dir()
        self.current_process = None
        
    def ensure_download_dir(self):
        """إنشاء مجلد التحميل"""
        os.makedirs(self.download_path, exist_ok=True)
        # إنشاء ملف .nomedia لإخفاء الملفات من معرض الصور
        nomedia_path = os.path.join(self.download_path, ".nomedia")
        if not os.path.exists(nomedia_path):
            try:
                open(nomedia_path, 'a').close()
            except:
                pass
    
    def validate_youtube_url(self, url):
        """التحقق من صحة رابط اليوتيوب"""
        youtube_patterns = [
            r'(?:https?://)?(?:www\.)?youtube\.com/watch\?v=[\w-]+',
            r'(?:https?://)?(?:www\.)?youtu\.be/[\w-]+',
            r'(?:https?://)?(?:www\.)?youtube\.com/playlist\?list=[\w-]+',
        ]
        return any(re.match(pattern, url) for pattern in youtube_patterns)
    
    def time_to_seconds(self, time_str):
        """تحويل الوقت من صيغة نصية إلى ثواني"""
        if not time_str or not time_str.strip():
            return None
        
        parts = str(time_str).strip().split(':')
        try:
            if len(parts) == 2:
                return int(parts[0]) * 60 + int(parts[1])
            elif len(parts) == 3:
                return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        except (ValueError, IndexError):
            pass
        return None
    
    def get_video_info(self, url):
        """الحصول على معلومات الفيديو"""
        try:
            cmd = [
                "yt-dlp",
                "--dump-json",
                "--quiet",
                "--no-warnings",
                "--socket-timeout", "10",
                url
            ]
            
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True
            )
            
            stdout, stderr = process.communicate(timeout=15)
            
            if process.returncode == 0 and stdout:
                info = json.loads(stdout)
                duration_seconds = info.get('duration', 0)
                duration_min = duration_seconds // 60
                duration_sec = duration_seconds % 60
                
                return {
                    'available': True,
                    'title': info.get('title', 'Unknown'),
                    'duration': f"{duration_min}:{duration_sec:02d}",
                    'channel': info.get('uploader', 'Unknown'),
                    'size': info.get('filesize', 'Unknown'),
                }
        except subprocess.TimeoutExpired:
            return {'available': False, 'error': 'انتهت مهلة الاتصال'}
        except Exception as e:
            return {'available': False, 'error': str(e)}
        
        return {'available': False, 'error': 'فشل الاتصال'}
    
    def download_audio(self, url, audio_format="mp3", start_time="", 
                      end_time="", progress_callback=None):
        """تحميل الصوت من الفيديو"""
        try:
            if not self.validate_youtube_url(url):
                return False, "رابط اليوتيوب غير صحيح ❌"
            
            filename = "%(title)s.%(ext)s"
            output_template = os.path.join(self.download_path, filename)
            
            # بناء الأمر
            cmd = [
                "yt-dlp",
                "-x",  # استخراج الصوت فقط
                "--audio-format", audio_format,
                "--audio-quality", "192",
                "-f", "bestaudio/best",
                "--quiet",
                "-o", output_template,
                url
            ]
            
            if progress_callback:
                progress_callback("🔄 جاري التحميل من السيرفر...")
            
            self.current_process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True
            )
            
            stdout, stderr = self.current_process.communicate(timeout=600)
            
            if self.current_process.returncode != 0:
                error_msg = stderr or "فشل في التحميل"
                return False, error_msg
            
            # البحث عن الملف المحمل
            downloaded_file = self._find_latest_file(audio_format)
            
            if not downloaded_file:
                return False, "لم يتم العثور على الملف المحمل"
            
            # القص إذا لزم الأمر
            if start_time or end_time:
                if progress_callback:
                    progress_callback("✂️ جاري قص الملف...")
                
                start_sec = self.time_to_seconds(start_time)
                end_sec = self.time_to_seconds(end_time)
                
                trimmed = self._trim_audio(
                    downloaded_file,
                    start_sec,
                    end_sec
                )
                
                if trimmed:
                    os.remove(downloaded_file)
                    downloaded_file = trimmed
            
            filename_only = os.path.basename(downloaded_file)
            file_size = os.path.getsize(downloaded_file) / (1024 * 1024)
            
            if progress_callback:
                progress_callback(f"✅ تم التحميل بنجاح!\n📁 {filename_only}\n💾 {file_size:.2f} MB")
            
            return True, downloaded_file
            
        except subprocess.TimeoutExpired:
            if self.current_process:
                self.current_process.kill()
            return False, "⏱️ انتهت مهلة الانتظار - الملف كبير جداً"
        except Exception as e:
            return False, f"❌ خطأ: {str(e)}"
    
    def _find_latest_file(self, extension):
        """إيجاد آخر ملف تم تحميله"""
        try:
            files = []
            for f in os.listdir(self.download_path):
                if f.endswith(f'.{extension}') and not f.startswith('.'):
                    filepath = os.path.join(self.download_path, f)
                    if os.path.isfile(filepath):
                        files.append((filepath, os.path.getmtime(filepath)))
            
            if files:
                return sorted(files, key=lambda x: x[1])[-1][0]
        except Exception as e:
            print(f"خطأ في البحث: {e}")
        return None
    
    def _trim_audio(self, input_file, start_sec, end_sec):
        """قص الملف الصوتي"""
        try:
            name, ext = os.path.splitext(input_file)
            output_file = f"{name}_trimmed{ext}"
            
            cmd = ["ffmpeg", "-i", input_file]
            
            if start_sec is not None:
                cmd.extend(["-ss", str(start_sec)])
            
            if end_sec is not None:
                cmd.extend(["-to", str(end_sec)])
            
            cmd.extend([
                "-c", "copy",
                "-y",
                "-loglevel", "quiet",
                output_file
            ])
            
            process = subprocess.run(
                cmd,
                capture_output=True,
                timeout=120,
                check=False
            )
            
            if process.returncode == 0 and os.path.exists(output_file):
                return output_file
        except Exception as e:
            print(f"خطأ في القص: {e}")
        
        return None
    
    def get_available_files(self):
        """الحصول على قائمة الملفات المحملة"""
        try:
            files = []
            for f in os.listdir(self.download_path):
                if not f.startswith('.'):
                    filepath = os.path.join(self.download_path, f)
                    if os.path.isfile(filepath):
                        size = os.path.getsize(filepath) / (1024 * 1024)
                        modified = datetime.fromtimestamp(
                            os.path.getmtime(filepath)
                        ).strftime("%H:%M - %d/%m")
                        files.append({
                            'name': f,
                            'path': filepath,
                            'size': f"{size:.2f} MB",
                            'modified': modified
                        })
            
            return sorted(files, key=lambda x: x['modified'], reverse=True)
        except Exception as e:
            print(f"خطأ: {e}")
            return []
    
    def cancel_download(self):
        """إلغاء التحميل الجاري"""
        if self.current_process:
            try:
                self.current_process.kill()
                return True
            except:
                pass
        return False


def main(page: ft.Page):
    """الدالة الرئيسية لبناء الواجهة"""
    
    page.title = "YouTube Downloader 📱"
    page.window_width = 480
    page.window_height = 900
    page.window_resizable = False
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 0
    page.rtl = True
    
    downloader = YouTubeDownloaderAndroid()
    
    # متغيرات الحالة
    is_downloading = False
    
    # ===== الرأس =====
    header = ft.Container(
        content=ft.Column([
            ft.Text(
                "🎵 تحميل من اليوتيوب",
                size=26,
                weight="bold",
                color=ft.colors.BLUE_400
            ),
            ft.Text(
                "تنزيل الموسيقى والصوت",
                size=12,
                color=ft.colors.BLUE_200
            )
        ], spacing=5, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        padding=15,
        bgcolor=ft.colors.BLUE_900,
        alignment=ft.alignment.center
    )
    
    # ===== حقل الرابط =====
    url_input = ft.TextField(
        label="🔗 رابط الفيديو",
        hint_text="https://www.youtube.com/watch?v=...",
        filled=True,
        min_lines=2,
        bgcolor=ft.colors.GREY_900,
        border_color=ft.colors.BLUE_400,
        text_size=12,
        color=ft.colors.WHITE
    )
    
    # ===== زر الحصول على معلومات =====
    video_info_text = ft.Text("", size=11, color=ft.colors.GREY_400)
    
    def on_get_info(e):
        url = url_input.value.strip()
        if not url:
            video_info_text.value = "❌ أدخل رابط صحيح"
            video_info_text.color = ft.colors.RED_400
        else:
            video_info_text.value = "⏳ جاري البحث عن معلومات الفيديو..."
            video_info_text.color = ft.colors.BLUE_400
            page.update()
            
            def fetch():
                info = downloader.get_video_info(url)
                
                if info.get('available'):
                    text = (
                        f"✅ العنوان: {info['title']}\n"
                        f"⏱️ المدة: {info['duration']}\n"
                        f"📺 القناة: {info['channel']}"
                    )
                    color = ft.colors.GREEN_400
                else:
                    text = f"❌ {info.get('error', 'فشل الاتصال')}"
                    color = ft.colors.RED_400
                
                video_info_text.value = text
                video_info_text.color = color
                page.update()
            
            thread = threading.Thread(target=fetch, daemon=True)
            thread.start()
    
    get_info_btn = ft.ElevatedButton(
        text="🔍 معلومات الفيديو",
        on_click=on_get_info,
        bgcolor=ft.colors.BLUE_700,
        color=ft.colors.WHITE,
        width=200
    )
    
    # ===== صيغة التحميل =====
    format_dropdown = ft.Dropdown(
        label="📂 صيغة التحميل",
        value="mp3",
        options=[
            ft.dropdown.Option("mp3", "MP3"),
            ft.dropdown.Option("m4a", "M4A"),
            ft.dropdown.Option("wav", "WAV"),
            ft.dropdown.Option("opus", "OPUS"),
        ],
        bgcolor=ft.colors.GREY_900,
        border_color=ft.colors.BLUE_400,
        text_size=12,
        color=ft.colors.WHITE
    )
    
    # ===== أوقات القص =====
    start_time = ft.TextField(
        label="⏱️ البداية (MM:SS)",
        hint_text="00:30",
        width=150,
        bgcolor=ft.colors.GREY_900,
        border_color=ft.colors.BLUE_400,
        text_size=11,
        color=ft.colors.WHITE
    )
    
    end_time = ft.TextField(
        label="⏱️ النهاية (MM:SS)",
        hint_text="02:45",
        width=150,
        bgcolor=ft.colors.GREY_900,
        border_color=ft.colors.BLUE_400,
        text_size=11,
        color=ft.colors.WHITE
    )
    
    # ===== شريط التقدم =====
    progress_bar = ft.ProgressBar(
        value=0,
        color=ft.colors.GREEN_400,
        bgcolor=ft.colors.GREY_800,
        height=4
    )
    
    # ===== رسالة الحالة =====
    status_text = ft.Text(
        "جاهز للتحميل ✓",
        size=12,
        color=ft.colors.GREEN_400,
        text_align=ft.TextAlign.CENTER
    )
    
    # ===== زر التحميل =====
    def on_download(e):
        nonlocal is_downloading
        
        if is_downloading:
            status_text.value = "التحميل جاري بالفعل ⏳"
            status_text.color = ft.colors.ORANGE_400
            page.update()
            return
        
        url = url_input.value.strip()
        if not url:
            status_text.value = "❌ أدخل رابط صحيح"
            status_text.color = ft.colors.RED_400
            page.update()
            return
        
        is_downloading = True
        progress_bar.value = 0
        status_text.value = "🔄 جاري التحميل..."
        status_text.color = ft.colors.BLUE_400
        page.update()
        
        def download():
            def update_status(msg):
                status_text.value = msg
                progress_bar.value = 0.7
                page.update()
            
            success, result = downloader.download_audio(
                url=url,
                audio_format=format_dropdown.value,
                start_time=start_time.value,
                end_time=end_time.value,
                progress_callback=update_status
            )
            
            nonlocal is_downloading
            is_downloading = False
            progress_bar.value = 1 if success else 0
            
            if success:
                status_text.value = result
                status_text.color = ft.colors.GREEN_400
            else:
                status_text.value = result
                status_text.color = ft.colors.RED_400
            
            page.update()
        
        thread = threading.Thread(target=download, daemon=True)
        thread.start()
    
    download_btn = ft.ElevatedButton(
        text="⬇️ ابدأ التحميل",
        on_click=on_download,
        bgcolor=ft.colors.GREEN_700,
        color=ft.colors.WHITE,
        width=200,
        height=45
    )
    
    # ===== زر الملفات =====
    def on_show_files(e):
        files = downloader.get_available_files()
        
        if not files:
            dlg = ft.AlertDialog(
                title=ft.Text("الملفات المحملة"),
                content=ft.Text("📭 لا توجد ملفات محملة")
            )
            page.dialog = dlg
            dlg.open()
            page.update()
            return
        
        files_column = ft.Column(spacing=5)
        
        for file_info in files:
            file_item = ft.Container(
                content=ft.Column([
                    ft.Text(
                        file_info['name'],
                        size=11,
                        weight="bold",
                        color=ft.colors.BLUE_300,
                        max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS
                    ),
                    ft.Text(
                        f"{file_info['size']} | {file_info['modified']}",
                        size=9,
                        color=ft.colors.GREY_400
                    )
                ], spacing=2),
                padding=10,
                bgcolor=ft.colors.GREY_900,
                border_radius=5,
                border=ft.border.all(1, ft.colors.BLUE_700)
            )
            files_column.add(file_item)
        
        dlg = ft.AlertDialog(
            title=ft.Text("📁 الملفات المحملة"),
            content=ft.Container(
                content=ft.ListView(
                    controls=[files_column],
                    spacing=5,
                    height=400
                ),
                height=400
            ),
            actions=[
                ft.TextButton("إغلاق", on_click=lambda x: (setattr(dlg, 'open', False), page.update()))
            ]
        )
        
        page.dialog = dlg
        dlg.open()
        page.update()
    
    files_btn = ft.ElevatedButton(
        text="📁 الملفات المحملة",
        on_click=on_show_files,
        bgcolor=ft.colors.BLUE_700,
        color=ft.colors.WHITE,
        width=200,
        height=45
    )
    
    # ===== المحتوى الرئيسي =====
    main_content = ft.Container(
        content=ft.Column([
            # قسم الرابط
            ft.Text("🔗 معلومات الفيديو", size=14, weight="bold", color=ft.colors.BLUE_300),
            url_input,
            ft.Row(
                [get_info_btn],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=10
            ),
            video_info_text,
            
            ft.Divider(height=15, color=ft.colors.GREY_800),
            
            # قسم الإعدادات
            ft.Text("⚙️ الإعدادات", size=14, weight="bold", color=ft.colors.BLUE_300),
            format_dropdown,
            
            ft.Divider(height=15, color=ft.colors.GREY_800),
            
            # قسم القص
            ft.Text("✂️ قص الملف (اختياري)", size=14, weight="bold", color=ft.colors.BLUE_300),
            ft.Row([start_time, end_time], spacing=10),
            
            ft.Divider(height=15, color=ft.colors.GREY_800),
            
            # شريط التقدم والحالة
            progress_bar,
            ft.Container(height=5),
            status_text,
            
            ft.Divider(height=15, color=ft.colors.GREY_800),
            
            # أزرار التحكم
            ft.Row(
                [download_btn, files_btn],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=10
            ),
            
            ft.Divider(height=15, color=ft.colors.GREY_800),
            
            # الملاحظات
            ft.Text("ℹ️ ملاحظات مهمة", size=12, weight="bold", color=ft.colors.BLUE_300),
            ft.Text(
                "• يتطلب Termux مع yt-dlp و ffmpeg\n"
                "• صيغة الوقت: MM:SS (مثل 01:30)\n"
                "• يمكن ترك أحد الأوقات فارغ\n"
                "• سيتم حفظ الملفات في YouTube_Downloads",
                size=10,
                color=ft.colors.GREY_400,
                height=90
            )
        ], 
        spacing=10,
        scroll=ft.ScrollMode.AUTO
        ),
        padding=15,
        bgcolor=ft.colors.GREY_950
    )
    
    # إضافة المحتوى للصفحة
    page.add(
        header,
        main_content
    )


if __name__ == "__main__":
    ft.app(target=main)
