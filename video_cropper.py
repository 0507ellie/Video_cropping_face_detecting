import cv2
import numpy as np
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk

class MeetingVideoCropper:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Meeting Video Cropper")
        self.root.geometry("1400x900")
        
        self.video_path = None
        self.cap = None
        self.current_frame = None
        self.current_frame_idx = 0
        self.total_frames = 0
        self.fps = 30
        
        self.is_playing = False
        self.is_selecting = False
        self.selection_start = None
        self.selected_regions = []  # [(frame_idx, (x, y, w, h)), ...]
        self.current_region = None
        
        self.tracker = None
        self.tracking_active = False
        self.last_tracked_box = None
        
        # Face detection for assistance
        self.face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        
        # Timeline update throttling
        self.timeline_update_pending = None
        
        self.setup_ui()
        
    def setup_ui(self):
        # Top controls
        control_frame = tk.Frame(self.root)
        control_frame.pack(side=tk.TOP, fill=tk.X, padx=10, pady=10)
        
        tk.Button(control_frame, text="Load Video", command=self.load_video, 
                 bg="#4CAF50", fg="white", padx=20, pady=5).pack(side=tk.LEFT, padx=5)
        tk.Button(control_frame, text="Select/Reselect Tile", command=self.start_selection,
                 bg="#2196F3", fg="white", padx=20, pady=5).pack(side=tk.LEFT, padx=5)
        tk.Button(control_frame, text="Play/Pause", command=self.toggle_play,
                 bg="#FF9800", fg="white", padx=20, pady=5).pack(side=tk.LEFT, padx=5)
        tk.Button(control_frame, text="Export Cropped", command=self.export_video,
                 bg="#9C27B0", fg="white", padx=20, pady=5).pack(side=tk.LEFT, padx=5)
        tk.Button(control_frame, text="Clear Selections", command=self.clear_selections,
                 bg="#f44336", fg="white", padx=20, pady=5).pack(side=tk.LEFT, padx=5)
        
        # Info label
        self.info_label = tk.Label(control_frame, text="Load a video to start | Shortcuts: SPACE=play/pause, S=select tile", 
                                   font=("Arial", 10))
        self.info_label.pack(side=tk.LEFT, padx=20)
        
        # Canvas for video display
        self.canvas = tk.Canvas(self.root, bg="black", cursor="cross")
        self.canvas.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=10)
        self.canvas.bind("<ButtonPress-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)
        
        # Keyboard shortcuts
        self.root.bind("<space>", lambda e: self.toggle_play())
        self.root.bind("s", lambda e: self.start_selection())
        self.root.bind("S", lambda e: self.start_selection())
        
        # Timeline frame
        timeline_frame = tk.Frame(self.root)
        timeline_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=10)
        
        tk.Label(timeline_frame, text="Timeline:").pack(side=tk.LEFT, padx=5)
        
        self.timeline = tk.Scale(timeline_frame, from_=0, to=100, orient=tk.HORIZONTAL,
                                command=self.on_timeline_change, length=1000)
        self.timeline.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        self.frame_label = tk.Label(timeline_frame, text="Frame: 0/0", width=15)
        self.frame_label.pack(side=tk.LEFT, padx=5)
        
        # Selection list
        list_frame = tk.Frame(self.root)
        list_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=10, pady=10)
        
        tk.Label(list_frame, text="Selected Keyframes:", font=("Arial", 10, "bold")).pack()
        
        self.selection_listbox = tk.Listbox(list_frame, width=25, height=15)
        self.selection_listbox.pack(fill=tk.BOTH, expand=True, pady=5)
        self.selection_listbox.bind("<Double-Button-1>", self.jump_to_selection)
        
        tk.Button(list_frame, text="Remove Selected", command=self.remove_selection,
                 bg="#f44336", fg="white").pack(pady=5)
        
    def load_video(self):
        file_path = filedialog.askopenfilename(
            title="Select Video File",
            filetypes=[("Video files", "*.mp4 *.avi *.mov *.mkv"), ("All files", "*.*")]
        )
        if not file_path:
            return
            
        self.video_path = file_path
        self.cap = cv2.VideoCapture(file_path)
        self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.fps = self.cap.get(cv2.CAP_PROP_FPS)
        
        self.timeline.config(to=self.total_frames - 1)
        self.current_frame_idx = 0
        self.selected_regions = []
        self.selection_listbox.delete(0, tk.END)
        
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ret, frame = self.cap.read()
        if ret:
            self.current_frame = frame
            self.display_frame()
            self.info_label.config(text=f"Loaded: {Path(file_path).name} ({self.total_frames} frames, {self.fps:.1f} fps)")
        
    def display_frame(self):
        if self.current_frame is None:
            return
            
        frame = self.current_frame.copy()
        
        # Draw current tracking box
        if self.tracking_active and self.last_tracked_box is not None:
            x, y, w, h = [int(v) for v in self.last_tracked_box]
            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 3)
            cv2.putText(frame, "TRACKING", (x, y - 10), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        elif self.last_tracked_box is not None and not self.tracking_active:
            # Show last known position in red when tracking is lost
            x, y, w, h = [int(v) for v in self.last_tracked_box]
            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 0, 255), 3)
            cv2.putText(frame, "LOST - RESELECT", (x, y - 10), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        
        # Draw selection rectangle while selecting
        if self.is_selecting and self.selection_start and self.current_region:
            x, y, w, h = self.current_region
            cv2.rectangle(frame, (x, y), (x + w, y + h), (255, 255, 0), 2)
        
        # Draw all saved regions with frame numbers
        active_keyframe = None
        for frame_idx, (rx, ry, rw, rh) in self.selected_regions:
            if frame_idx == self.current_frame_idx:
                cv2.rectangle(frame, (rx, ry), (rx + rw, ry + rh), (0, 255, 255), 3)
                cv2.putText(frame, f"Keyframe {frame_idx}", (rx, ry - 10),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
            elif frame_idx <= self.current_frame_idx:
                active_keyframe = (frame_idx, (rx, ry, rw, rh))
        
        # Show which keyframe is being used for tracking
        if active_keyframe and self.tracking_active:
            kf_idx, _ = active_keyframe
            cv2.putText(frame, f"Using Keyframe: {kf_idx}", (10, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
        
        # Detect faces for guidance
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self.face_cascade.detectMultiScale(gray, 1.1, 4, minSize=(30, 30))
        for (fx, fy, fw, fh) in faces:
            cv2.rectangle(frame, (fx, fy), (fx + fw, fy + fh), (255, 0, 255), 1)
        
        # Resize for display
        canvas_w = self.canvas.winfo_width()
        canvas_h = self.canvas.winfo_height()
        if canvas_w <= 1 or canvas_h <= 1:
            canvas_w, canvas_h = 1280, 720
            
        frame_h, frame_w = frame.shape[:2]
        scale = min(canvas_w / frame_w, canvas_h / frame_h)
        new_w, new_h = int(frame_w * scale), int(frame_h * scale)
        
        self.display_scale = scale
        self.display_offset_x = (canvas_w - new_w) // 2
        self.display_offset_y = (canvas_h - new_h) // 2
        
        resized = cv2.resize(frame, (new_w, new_h))
        frame_rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(frame_rgb)
        self.photo = ImageTk.PhotoImage(image=img)
        
        self.canvas.delete("all")
        self.canvas.create_image(self.display_offset_x, self.display_offset_y, 
                                image=self.photo, anchor=tk.NW)
        
        self.frame_label.config(text=f"Frame: {self.current_frame_idx}/{self.total_frames - 1}")
        
    def on_timeline_change(self, value):
        if self.cap is None:
            return
        
        # Cancel pending update if exists
        if self.timeline_update_pending:
            self.root.after_cancel(self.timeline_update_pending)
        
        # Schedule update with small delay to throttle rapid changes
        self.timeline_update_pending = self.root.after(50, lambda: self._do_timeline_update(value))
    
    def _do_timeline_update(self, value):
        frame_idx = int(float(value))
        if frame_idx == self.current_frame_idx:
            return
            
        self.is_playing = False
        self.current_frame_idx = frame_idx
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ret, frame = self.cap.read()
        if ret:
            self.current_frame = frame
            
            # Use interpolation for quick preview during scrubbing
            interpolated_box = self.interpolate_bbox(frame_idx)
            if interpolated_box:
                self.last_tracked_box = interpolated_box
                self.tracking_active = True
            else:
                self.tracking_active = False
                self.last_tracked_box = None
            
            self.display_frame()
        
        self.timeline_update_pending = None
        
    def start_selection(self):
        if self.cap is None:
            messagebox.showwarning("No Video", "Please load a video first")
            return
        
        # Always allow manual reselection
        was_playing = self.is_playing
        self.is_playing = False  # Pause when selecting
        self.is_selecting = True
        self.tracking_active = False  # Stop current tracking
        self.tracker = None  # Reset tracker
        
        if was_playing:
            self.info_label.config(text="Paused. Draw a rectangle around the child's tile to correct tracking")
        else:
            self.info_label.config(text="Draw a rectangle around the child's tile")
        
    def on_mouse_down(self, event):
        if not self.is_selecting:
            return
            
        # Convert canvas coords to frame coords
        x = int((event.x - self.display_offset_x) / self.display_scale)
        y = int((event.y - self.display_offset_y) / self.display_scale)
        self.selection_start = (x, y)
        
    def on_mouse_drag(self, event):
        if not self.is_selecting or self.selection_start is None:
            return
            
        x = int((event.x - self.display_offset_x) / self.display_scale)
        y = int((event.y - self.display_offset_y) / self.display_scale)
        
        x1, y1 = self.selection_start
        w = abs(x - x1)
        h = abs(y - y1)
        x = min(x, x1)
        y = min(y, y1)
        
        self.current_region = (x, y, w, h)
        self.display_frame()
        
    def on_mouse_up(self, event):
        if not self.is_selecting or self.selection_start is None:
            return
            
        x = int((event.x - self.display_offset_x) / self.display_scale)
        y = int((event.y - self.display_offset_y) / self.display_scale)
        
        x1, y1 = self.selection_start
        w = abs(x - x1)
        h = abs(y - y1)
        x = min(x, x1)
        y = min(y, y1)
        
        if w > 20 and h > 20:  # Minimum size
            # Clamp to frame boundaries
            frame_h, frame_w = self.current_frame.shape[:2]
            x = max(0, min(x, frame_w - w))
            y = max(0, min(y, frame_h - h))
            w = min(w, frame_w - x)
            h = min(h, frame_h - y)
            
            bbox = (x, y, w, h)
            
            # Check if this is a reselection at the same frame
            replaced = False
            for i, (frame_idx, _) in enumerate(self.selected_regions):
                if frame_idx == self.current_frame_idx:
                    self.selected_regions[i] = (self.current_frame_idx, bbox)
                    self.selection_listbox.delete(i)
                    self.selection_listbox.insert(i, f"Frame {self.current_frame_idx}: ({x},{y},{w},{h})")
                    replaced = True
                    break
            
            if not replaced:
                self.selected_regions.append((self.current_frame_idx, bbox))
                self.selection_listbox.insert(tk.END, f"Frame {self.current_frame_idx}: ({x},{y},{w},{h})")
            
            # Initialize/reinitialize tracker
            self.tracker = cv2.TrackerCSRT_create()
            self.tracker.init(self.current_frame, bbox)
            self.tracking_active = True
            self.last_tracked_box = bbox
            
            action = "corrected" if replaced else "selected"
            self.info_label.config(text=f"Tile {action} at frame {self.current_frame_idx}. Press SPACE or Play to continue.")
        else:
            self.info_label.config(text="Selection too small. Try again.")
        
        self.is_selecting = False
        self.selection_start = None
        self.current_region = None
        self.display_frame()
        
    def toggle_play(self):
        if self.cap is None:
            return
            
        self.is_playing = not self.is_playing
        if self.is_playing:
            # Reinitialize tracker when starting playback
            if self.selected_regions:
                applicable_keyframe = None
                for kf_idx, bbox in sorted(self.selected_regions, key=lambda x: x[0]):
                    if kf_idx <= self.current_frame_idx:
                        applicable_keyframe = (kf_idx, bbox)
                    else:
                        break
                
                if applicable_keyframe is not None:
                    kf_frame_idx, bbox = applicable_keyframe
                    
                    # Only reinitialize if we don't have active tracking
                    if not self.tracking_active or self.tracker is None:
                        self.tracker = cv2.TrackerCSRT_create()
                        self.tracker.init(self.current_frame, self.last_tracked_box if self.last_tracked_box else bbox)
                        self.tracking_active = True
            
            self.play_video()
            
    def play_video(self):
        if not self.is_playing or self.cap is None:
            return
            
        if self.current_frame_idx >= self.total_frames - 1:
            self.is_playing = False
            return
            
        self.current_frame_idx += 1
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, self.current_frame_idx)
        ret, frame = self.cap.read()
        
        if ret:
            self.current_frame = frame
            
            # Update tracking
            if self.tracking_active and self.tracker is not None:
                ret, box = self.tracker.update(frame)
                if ret:
                    self.last_tracked_box = box
                else:
                    self.is_playing = False
                    self.tracking_active = False
                    self.info_label.config(text="⚠️ Tracking lost! Click 'Select Tile' to reselect the child's tile.")
                    messagebox.showwarning("Tracking Lost", 
                                         "Tracking failed. Please:\n1. Click 'Select Tile'\n2. Draw box around child's tile\n3. Continue playing")
                    return  # Stop playing
            
            self.timeline.set(self.current_frame_idx)
            self.display_frame()
            
        delay = int(1000 / self.fps)
        self.root.after(delay, self.play_video)
        
    def jump_to_selection(self, event):
        selection = self.selection_listbox.curselection()
        if not selection:
            return
            
        idx = selection[0]
        frame_idx, bbox = self.selected_regions[idx]
        self.current_frame_idx = frame_idx
        self.timeline.set(frame_idx)
        self.on_timeline_change(frame_idx)
        
    def remove_selection(self):
        selection = self.selection_listbox.curselection()
        if not selection:
            return
            
        idx = selection[0]
        del self.selected_regions[idx]
        self.selection_listbox.delete(idx)
        self.display_frame()
        
    def clear_selections(self):
        self.selected_regions = []
        self.selection_listbox.delete(0, tk.END)
        self.tracking_active = False
        self.tracker = None
        self.last_tracked_box = None
        self.display_frame()
        self.info_label.config(text="All selections cleared")
        
    def interpolate_bbox(self, frame_idx):
        """Interpolate bounding box for frames between keyframes"""
        if not self.selected_regions:
            return None
            
        # Sort keyframes by frame index
        sorted_keyframes = sorted(self.selected_regions, key=lambda x: x[0])
        
        # Find surrounding keyframes
        before = None
        after = None
        
        for kf_idx, bbox in sorted_keyframes:
            if kf_idx <= frame_idx:
                before = (kf_idx, bbox)
            if kf_idx > frame_idx and after is None:
                after = (kf_idx, bbox)
                
        if before is None and after is None:
            return None
        elif before is None:
            # Before first keyframe, use first keyframe
            return after[1]
        elif after is None:
            # After last keyframe, use last keyframe
            return before[1]
        elif before[0] == frame_idx:
            # Exactly at keyframe
            return before[1]
        elif after[0] == frame_idx:
            # Exactly at keyframe
            return after[1]
        else:
            # Linear interpolation between keyframes
            t = (frame_idx - before[0]) / (after[0] - before[0])
            x1, y1, w1, h1 = before[1]
            x2, y2, w2, h2 = after[1]
            x = int(x1 + t * (x2 - x1))
            y = int(y1 + t * (y2 - y1))
            w = int(w1 + t * (w2 - w1))
            h = int(h1 + t * (h2 - h1))
            return (x, y, w, h)
            
    def export_video(self):
        if self.cap is None or not self.selected_regions:
            messagebox.showwarning("No Data", "Please load a video and select at least one tile")
            return
            
        output_path = filedialog.asksaveasfilename(
            defaultextension=".mp4",
            filetypes=[("MP4 files", "*.mp4"), ("All files", "*.*")]
        )
        if not output_path:
            return
            
        self.info_label.config(text="Exporting... Please wait")
        self.root.update()
        
        # Sort keyframes by frame index
        self.selected_regions.sort(key=lambda x: x[0])
        
        # Prepare video writer
        first_bbox = self.selected_regions[0][1]
        _, _, crop_w, crop_h = first_bbox
        
        # Make dimensions even (required for H264)
        crop_w = crop_w + (crop_w % 2)
        crop_h = crop_h + (crop_h % 2)
        
        # Try different codecs
        fourcc_options = [
            ('avc1', 'H264'),
            ('mp4v', 'MPEG-4'),
            ('XVID', 'XVID'),
            ('MJPG', 'MJPEG')
        ]
        
        out = None
        for fourcc_code, codec_name in fourcc_options:
            try:
                fourcc = cv2.VideoWriter_fourcc(*fourcc_code)
                out = cv2.VideoWriter(output_path, fourcc, self.fps, (crop_w, crop_h))
                if out.isOpened():
                    self.info_label.config(text=f"Using {codec_name} codec...")
                    self.root.update()
                    break
                else:
                    out.release()
                    out = None
            except:
                continue
        
        if out is None or not out.isOpened():
            messagebox.showerror("Export Error", "Could not initialize video writer. Try installing ffmpeg.")
            return
        
        # Reset video
        cap_export = cv2.VideoCapture(self.video_path)
        
        # Initialize tracker for first keyframe
        frame_idx, bbox = self.selected_regions[0]
        cap_export.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ret, frame = cap_export.read()
        
        if not ret:
            messagebox.showerror("Export Error", "Could not read video frames")
            out.release()
            cap_export.release()
            return
        
        tracker = cv2.TrackerCSRT_create()
        tracker.init(frame, bbox)
        current_bbox = bbox
        
        keyframe_idx = 0
        total_frames = int(cap_export.get(cv2.CAP_PROP_FRAME_COUNT))
        
        # Go back to start
        cap_export.set(cv2.CAP_PROP_POS_FRAMES, 0)
        
        for i in range(total_frames):
            ret, frame = cap_export.read()
            if not ret:
                break
                
            # Check if we need to reinitialize tracker at keyframe
            if keyframe_idx < len(self.selected_regions):
                kf_idx, kf_bbox = self.selected_regions[keyframe_idx]
                if i == kf_idx:
                    tracker = cv2.TrackerCSRT_create()
                    tracker.init(frame, kf_bbox)
                    current_bbox = kf_bbox
                    if keyframe_idx < len(self.selected_regions) - 1:
                        keyframe_idx += 1
            
            # Update tracker or use interpolation
            if i >= self.selected_regions[0][0]:  # Only process after first keyframe
                ret_track, box = tracker.update(frame)
                if ret_track:
                    current_bbox = box
                else:
                    # Use interpolated bbox if tracking fails
                    current_bbox = self.interpolate_bbox(i)
                    if current_bbox:
                        tracker = cv2.TrackerCSRT_create()
                        tracker.init(frame, current_bbox)
            else:
                # Before first keyframe, skip
                continue
            
            if current_bbox:
                x, y, w, h = [int(v) for v in current_bbox]
                frame_h, frame_w = frame.shape[:2]
                
                # Clamp coordinates
                x = max(0, min(x, frame_w - w))
                y = max(0, min(y, frame_h - h))
                w = min(w, frame_w - x)
                h = min(h, frame_h - y)
                
                if w > 0 and h > 0:
                    cropped = frame[y:y+h, x:x+w]
                    
                    # Resize to match output dimensions
                    if cropped.shape[0] != crop_h or cropped.shape[1] != crop_w:
                        cropped = cv2.resize(cropped, (crop_w, crop_h))
                    
                    out.write(cropped)
            
            if i % 30 == 0:
                progress = int((i / total_frames) * 100)
                self.info_label.config(text=f"Exporting... {progress}%")
                self.root.update()
        
        cap_export.release()
        out.release()
        
        # Verify output file
        if Path(output_path).exists() and Path(output_path).stat().st_size > 0:
            self.info_label.config(text=f"Exported successfully!")
            messagebox.showinfo("Export Complete", f"Cropped video saved to:\n{output_path}\n\nSize: {Path(output_path).stat().st_size / 1024 / 1024:.2f} MB")
        else:
            self.info_label.config(text="Export failed")
            messagebox.showerror("Export Error", "Output file is empty or invalid")
        
    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    app = MeetingVideoCropper()
    app.run()
