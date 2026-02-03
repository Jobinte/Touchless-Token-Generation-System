import cv2
import mediapipe as mp
import time
import tkinter as tk
from tkinter import messagebox
import numpy as np

# --- TRY IMPORTING FACE RECOGNITION (Safe Mode) ---
try:
    import face_recognition
    FACE_LIB_AVAILABLE = True
    print("✅ Face Recognition Library Loaded.")
except ImportError:
    FACE_LIB_AVAILABLE = False
    print("⚠️ WARNING: 'face_recognition' not installed. Face Anti-Spam will be disabled.")

# --- GLOBAL SETTINGS ---
class SystemSettings:
    def __init__(self):
        self.max_tokens = 50           # Default limit
        self.cool_down_time = 30       # Default wait time per person
        self.limit_enabled = True      # Is the limit active?
        self.face_prevention = False   # Is face check active?

settings = SystemSettings()

# --- ADMIN PANEL (GUI) ---
def open_admin_panel(system_instance):
    root = tk.Tk()
    root.title("Admin Control Panel")
    root.geometry("400x400")
    
    tk.Label(root, text="System Configuration", font=("Arial", 16, "bold")).pack(pady=10)
    
    # 1. Reset Button (New Feature)
    def reset_counter():
        system_instance.token_count = 0
        messagebox.showinfo("Reset", "Token counter has been reset to 0.")
    
    tk.Button(root, text="🔄 Reset Token Counter to 0", command=reset_counter, 
              bg="orange", fg="black", font=("Arial", 10)).pack(pady=5)

    # 2. Max Token Limit
    frame_max = tk.Frame(root)
    frame_max.pack(pady=10)
    tk.Label(frame_max, text="Max Tokens (e.g. 50): ").pack(side=tk.LEFT)
    entry_max = tk.Entry(frame_max, width=10)
    entry_max.insert(0, str(settings.max_tokens))
    entry_max.pack(side=tk.LEFT)
    
    # 3. Cool Down Time
    frame_cool = tk.Frame(root)
    frame_cool.pack(pady=10)
    tk.Label(frame_cool, text="Cool-down Seconds: ").pack(side=tk.LEFT)
    entry_cool = tk.Entry(frame_cool, width=10)
    entry_cool.insert(0, str(settings.cool_down_time))
    entry_cool.pack(side=tk.LEFT)
    
    # 4. Toggles
    var_face = tk.BooleanVar(value=settings.face_prevention)
    chk_face = tk.Checkbutton(root, text="Enable Face Anti-Spam (One Person One Token)", variable=var_face)
    chk_face.pack(pady=5)
    
    if not FACE_LIB_AVAILABLE:
        chk_face.config(state="disabled", text="Face Lib Not Installed (Disabled)")

    def save_settings():
        try:
            settings.max_tokens = int(entry_max.get())
            settings.cool_down_time = int(entry_cool.get())
            settings.face_prevention = var_face.get()
            messagebox.showinfo("Saved", "Settings Updated Successfully!")
            root.destroy()
        except ValueError:
            messagebox.showerror("Error", "Please enter valid numbers.")

    tk.Button(root, text="Save & Close", command=save_settings, bg="green", fg="white", width=20, height=2).pack(pady=20)
    root.mainloop()

# --- MAIN SYSTEM CLASS ---
class HybridTokenSystem:
    def __init__(self):
        # MediaPipe Setup
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.7)
        self.mp_draw = mp.solutions.drawing_utils
        
        # System State
        self.token_count = 0  # This acts as the current token number (1, 2, 3...)
        self.gesture_start_time = 0
        self.is_holding = False
        
        # Face Database for Cooldowns
        self.recent_faces = []

    def is_open_palm(self, landmarks):
        """Returns True if at least 4 fingers are extended."""
        fingers_up = 0
        tip_ids = [8, 12, 16, 20] # Fingertips
        
        # Thumb Logic
        if landmarks[4].x < landmarks[3].x: fingers_up += 1
        
        # Fingers Logic
        for id in tip_ids:
            if landmarks[id].y < landmarks[id - 2].y:
                fingers_up += 1
        
        return fingers_up >= 4

    def check_face_permission(self, frame_rgb):
        """Checks if the user's face is in the timeout list."""
        if not FACE_LIB_AVAILABLE:
            return True, "Lib Missing"

        # Detect Faces
        face_locs = face_recognition.face_locations(frame_rgb, model="hog")
        encodings = face_recognition.face_encodings(frame_rgb, face_locs)
        
        if not encodings:
            return False, "Face Not Detected! Look at Camera."
        
        current_face = encodings[0]
        now = time.time()
        
        # Remove expired cooldowns
        self.recent_faces = [
            (enc, t) for (enc, t) in self.recent_faces 
            if now - t < settings.cool_down_time
        ]
        
        # Check against database
        known_encodings = [data[0] for data in self.recent_faces]
        if len(known_encodings) > 0:
            matches = face_recognition.compare_faces(known_encodings, current_face, tolerance=0.6)
            if True in matches:
                match_index = matches.index(True)
                wait_time = int(settings.cool_down_time - (now - self.recent_faces[match_index][1]))
                return False, f"WAIT {wait_time}s (Spam Protection)"
        
        # Access Granted
        self.recent_faces.append((current_face, now))
        return True, "Access Granted"

    def run(self):
        cap = cv2.VideoCapture(0)
        cap.set(3, 640)
        cap.set(4, 480)
        
        print("System Running... Press 'a' for Admin, 'q' to Quit.")

        while True:
            success, img = cap.read()
            if not success: break
            
            # Flip for mirror effect
            img = cv2.flip(img, 1)
            img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            
            results = self.hands.process(img_rgb)
            
            # Defaults
            status_text = "Show Open Palm"
            color_box = (40, 40, 40) # Dark Gray
            
            # --- LOGIC 1: MAX LIMIT CHECK ---
            if settings.limit_enabled and self.token_count >= settings.max_tokens:
                status_text = "LIMIT REACHED (No More Tokens)"
                color_box = (0, 0, 255) # Red
            
            # --- LOGIC 2: GESTURE DETECTION ---
            elif results.multi_hand_landmarks:
                for hand_lms in results.multi_hand_landmarks:
                    self.mp_draw.draw_landmarks(img, hand_lms, self.mp_hands.HAND_CONNECTIONS)
                    
                    if self.is_open_palm(hand_lms.landmark):
                        if not self.is_holding:
                            self.is_holding = True
                            self.gesture_start_time = time.time()
                        
                        duration = time.time() - self.gesture_start_time
                        
                        # --- LOGIC 3: TIMER COMPLETE (2 Seconds) ---
                        if duration >= 2.0:
                            
                            # A. Face Check (if enabled)
                            if settings.face_prevention:
                                cv2.putText(img, "Scanning Face...", (50, 240), cv2.FONT_HERSHEY_SIMPLEX, 1, (255,255,0), 2)
                                cv2.imshow("Token System", img)
                                cv2.waitKey(1)
                                allowed, msg = self.check_face_permission(img_rgb)
                            else:
                                allowed, msg = True, ""

                            # B. Grant Token
                            if allowed:
                                self.token_count += 1
                                token_number = self.token_count
                                outcome_msg = f"TOKEN #{token_number} GENERATED!"
                                outcome_color = (0, 255, 0) # Green
                            else:
                                outcome_msg = msg # e.g. "WAIT 20s"
                                outcome_color = (0, 0, 255) # Red
                            
                            # C. Show Result Screen
                            cv2.rectangle(img, (0,0), (640,480), outcome_color, -1)
                            cv2.putText(img, outcome_msg, (50, 240), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255,255,255), 3)
                            
                            # Show "Next Token" info
                            if allowed:
                                remaining = settings.max_tokens - self.token_count
                                cv2.putText(img, f"Remaining: {remaining}", (200, 300), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255,255,255), 2)
                            
                            cv2.imshow("Token System", img)
                            cv2.waitKey(2000) # Freeze screen for 2s
                            
                            self.is_holding = False
                            continue 
                            
                        else:
                            # Holding Progress
                            pct = int((duration / 2.0) * 100)
                            status_text = f"HOLDING... {pct}%"
                            color_box = (255, 165, 0) # Orange

                    else:
                        self.is_holding = False
            else:
                self.is_holding = False 
            
            # --- DRAW UI ---
            cv2.rectangle(img, (0,0), (640, 80), color_box, -1)
            cv2.putText(img, status_text, (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (255,255,255), 2)
            
            # Info Bar (Bottom)
            info_text = f"Token: {self.token_count} / {settings.max_tokens}"
            cv2.putText(img, info_text, (400, 460), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0,255,0), 2)
            cv2.putText(img, "Press 'a' for Admin", (10, 460), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200,200,200), 1)

            cv2.imshow("Token System", img)
            
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'): break
            elif key == ord('a'): open_admin_panel(self)

        cap.release()
        cv2.destroyAllWindows()

if __name__ == "__main__":
    app = HybridTokenSystem()
    app.run()