"""
TikTok Live ID Monitor
Monitors TikTok live chat for numeric IDs (4-9 digits), displays them in a GUI,
and manages temporary/permanent bans with persistence.
"""

# DPI Awareness for crisp rendering on high-DPI displays
import ctypes
try:
    # Type ignore for Windows-specific API
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # type: ignore
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()  # type: ignore
    except Exception:
        pass  # Not on Windows or already set

import re
import tkinter as tk
from tkinter import ttk, simpledialog
from TikTokLive import TikTokLiveClient
from TikTokLive.events import ConnectEvent, CommentEvent
import pickle
import os
from datetime import datetime
from collections import defaultdict


class IDMonitor:
    def __init__(self):
        # File paths for persistence
        self.ban_file = "permanent_bans.pkl"
        self.temp_block_file = "temp_blocks.pkl"
        
        # ID pattern: 4-9 digits, can be surrounded by non-digits
        self.id_pattern = re.compile(r'\b(\d{4,9})\b')
        
        # Data structures
        self.active_ids = {}  # {id: username} - Currently displayed (max 10)
        self.waiting_queue = []  # [(id, username), ...] - Waiting to be displayed
        self.temp_blocked = self.load_temp_blocks()  # IDs deleted this session (now persisted!)
        self.permanent_bans = self.load_permanent_bans()  # {id: {"reason": str, "date": str}}
        self.user_submissions = defaultdict(set)  # {username: set(ids)}
        
        # Queue settings
        self.MAX_VISIBLE_IDS = 10
        self.paused = False  # Pause incoming requests
        
        # GUI attributes (initialized here to avoid PyCharm warnings)
        self.root = None  # type: tk.Tk
        self.queue_label = None  # type: tk.Label
        self.id_frame = None  # type: tk.Frame
        self.status_label = None  # type: tk.Label
        self.pause_button = None  # type: tk.Button
        
        # GUI setup
        self.setup_gui()
        
        # Initialize queue display
        self.update_queue_display()
        
        # TikTok client (you'll need to set your username)
        self.client = None
        
    def load_temp_blocks(self):
        """Load temporary block list from pickle file with user prompt"""
        if os.path.exists(self.temp_block_file):
            try:
                with open(self.temp_block_file, 'rb') as f:
                    blocks = pickle.load(f)
                    
                if blocks:
                    print(f"[SYSTEM] Found {len(blocks)} temporary blocks from previous session")
                    print("[SYSTEM] These are IDs you deleted (X button) before")
                    
                    # Ask user if they want to keep them
                    response = input("\nKeep temporary blocks? (Y/N): ").strip().upper()
                    
                    if response == 'Y':
                        print(f"[SYSTEM] Keeping {len(blocks)} temporary blocks")
                        return blocks
                    else:
                        print("[SYSTEM] Clearing temporary blocks - fresh start!")
                        # Delete the file
                        os.remove(self.temp_block_file)
                        return set()
                else:
                    return set()
            except Exception as load_error:
                print(f"[ERROR] Failed to load temp blocks: {load_error}")
                return set()
        return set()
    
    def save_temp_blocks(self):
        """Save temporary block list to pickle file"""
        try:
            with open(self.temp_block_file, 'wb') as f:
                pickle.dump(self.temp_blocked, f)
            print(f"[SYSTEM] Saved {len(self.temp_blocked)} temporary blocks")
        except Exception as save_error:
            print(f"[ERROR] Failed to save temp blocks: {save_error}")
    
    def load_permanent_bans(self):
        """Load permanent ban list from pickle file"""
        if os.path.exists(self.ban_file):
            try:
                with open(self.ban_file, 'rb') as f:
                    bans = pickle.load(f)
                    print(f"[SYSTEM] Loaded {len(bans)} permanent bans")
                    return bans
            except Exception as load_error:
                print(f"[ERROR] Failed to load ban file: {load_error}")
                return {}
        return {}
    
    def save_permanent_bans(self):
        """Save permanent ban list to pickle file"""
        try:
            with open(self.ban_file, 'wb') as f:
                pickle.dump(self.permanent_bans, f)
            print(f"[SYSTEM] Saved {len(self.permanent_bans)} permanent bans")
        except Exception as save_error:
            print(f"[ERROR] Failed to save ban file: {save_error}")
    
    def setup_gui(self):
        """Create the GUI window"""
        self.root = tk.Tk()
        self.root.title("ID Monitor")
        self.root.geometry("280x260")
        self.root.configure(bg='#1e1e1e')
        
        # Make window stay on top
        self.root.attributes('-topmost', True)
        
        # Compact header: Title + Queue in same row - full width
        header_frame = tk.Frame(self.root, bg='#1e1e1e')
        header_frame.pack(fill='both', padx=0, pady=3)
        
        title = tk.Label(
            header_frame, 
            text="IDs", 
            font=('Segoe UI', 11, 'bold'),
            bg='#1e1e1e',
            fg='#ffffff',
            padx=6
        )
        title.pack(side='left')
        
        # PAUSE/RESUME button - BIG and OBVIOUS
        self.pause_button = tk.Button(
            header_frame,
            text="⏸ PAUSE",
            font=('Segoe UI', 9, 'bold'),
            bg='#ff9800',  # Orange
            fg='#ffffff',
            command=self.toggle_pause,
            cursor='hand2',
            padx=10,
            pady=2
        )
        self.pause_button.pack(side='left', padx=10)
        
        # Queue counter - compact on right side, NOT stretched
        self.queue_label = tk.Label(
            header_frame,
            text="Queue: 0",
            font=('Segoe UI', 10, 'bold'),
            bg='#2d2d2d',
            fg='#888888',
            padx=8,
            pady=3
        )
        self.queue_label.pack(side='right', padx=6)
        
        # Scrollable frame for ID list - NO padding so bars touch edges
        container = tk.Frame(self.root, bg='#2d2d2d')
        container.pack(fill='both', expand=True)
        
        canvas = tk.Canvas(container, bg='#2d2d2d', highlightthickness=0, bd=0)
        scrollbar = ttk.Scrollbar(container, orient='vertical', command=canvas.yview)
        
        self.id_frame = tk.Frame(canvas, bg='#2d2d2d', bd=0)
        self.id_frame.bind(
            '<Configure>',
            lambda e: canvas.configure(scrollregion=canvas.bbox('all'))
        )
        
        canvas.create_window((0, 0), window=self.id_frame, anchor='nw', width=canvas.winfo_reqwidth())
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # Bind to set canvas width properly
        def on_canvas_configure(event):
            canvas.itemconfig(canvas.find_all()[0], width=event.width - scrollbar.winfo_width())
        canvas.bind('<Configure>', on_canvas_configure)
        
        canvas.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')
        
        # Compact status bar - full width
        self.status_label = tk.Label(
            self.root,
            text="Waiting...",
            font=('Segoe UI', 8),
            bg='#1e1e1e',
            fg='#888888',
            anchor='w',
            padx=6
        )
        self.status_label.pack(side='bottom', fill='x', pady=2)
    
    def add_id_to_gui(self, id_num, username):
        """Add an ID entry to the GUI at the TOP - bars touch edges"""
        frame = tk.Frame(self.id_frame, bg='#3d3d3d', pady=4, padx=6, bd=0)
        frame.pack(side='top', fill='x', pady=1, padx=0, expand=True)
        
        # ID + username label - NO truncation, better font, antialiased
        display_text = f"{id_num} ({username})"
        id_label = tk.Label(
            frame,
            text=display_text,
            font=('Segoe UI', 10),  # Modern font with antialiasing, bigger size
            bg='#3d3d3d',
            fg='#ffffff',
            anchor='w'
        )
        id_label.pack(side='left', fill='x', expand=True)
        
        # Copy button - new!
        copy_btn = tk.Button(
            frame,
            text="C",
            font=('Segoe UI', 9, 'bold'),
            bg='#4CAF50',  # Green for copy
            fg='#ffffff',
            width=2,
            command=lambda id_to_copy=id_num: self.copy_id(id_to_copy),
            bd=0,
            activebackground='#45a049',
            cursor='hand2'
        )
        copy_btn.pack(side='right', padx=2)
        
        # Ban button - more visible and satisfying
        ban_btn = tk.Button(
            frame,
            text="B",
            font=('Segoe UI', 9, 'bold'),
            bg='#ff4444',
            fg='#ffffff',
            width=2,
            command=lambda id_to_ban=id_num, user_to_ban=username, frame_to_remove=frame: 
                self.ban_id(id_to_ban, user_to_ban, frame_to_remove),
            bd=0,
            activebackground='#cc0000',
            cursor='hand2'
        )
        ban_btn.pack(side='right', padx=2)
        
        # Delete button - more visible and satisfying
        del_btn = tk.Button(
            frame,
            text="X",
            font=('Segoe UI', 9, 'bold'),
            bg='#555555',
            fg='#ffffff',
            width=2,
            command=lambda id_to_del=id_num, user_to_del=username, frame_to_remove=frame: 
                self.delete_id(id_to_del, user_to_del, frame_to_remove),
            bd=0,
            activebackground='#333333',
            cursor='hand2'
        )
        del_btn.pack(side='right')
    
    def toggle_pause(self):
        """Toggle pause state for incoming requests"""
        self.paused = not self.paused
        
        if self.paused:
            self.pause_button.config(
                text="▶ RESUME",
                bg='#4CAF50'  # Green
            )
            print("\n" + "="*60)
            print("[PAUSED] No longer accepting new ID submissions!")
            print("="*60 + "\n")
        else:
            self.pause_button.config(
                text="⏸ PAUSE",
                bg='#ff9800'  # Orange
            )
            print("\n" + "="*60)
            print("[RESUMED] Now accepting ID submissions again")
            print("="*60 + "\n")
    
    def copy_id(self, id_num):
        """Copy ID to clipboard"""
        self.root.clipboard_clear()
        self.root.clipboard_append(id_num)
        self.root.update()  # Required for clipboard to work
        print(f"[COPY] ID {id_num} copied to clipboard")
    
    def delete_id(self, id_num, username, frame):
        """Remove ID from active list (temp block) and process next in queue"""
        if id_num in self.active_ids:
            del self.active_ids[id_num]
            self.temp_blocked.add(id_num)
            self.save_temp_blocks()  # Save immediately after blocking
            
            # Free user from submission tracking
            if username in self.user_submissions:
                self.user_submissions[username].discard(id_num)
            
            frame.destroy()
            print(f"[DELETE] ID {id_num} by {username} - temp blocked this session")
            
            # Process next ID from waiting queue
            self.process_next_in_queue()
            
            self.update_status()
    
    def ban_id(self, id_num, username, frame):
        """Permanently ban an ID and process next in queue"""
        # Ask for ban reason
        reason = simpledialog.askstring(
            "Ban Reason",
            f"Reason for banning ID {id_num}?",
            parent=self.root
        )
        
        if reason:
            self.permanent_bans[id_num] = {
                "reason": reason,
                "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "banned_by": username
            }
            self.save_permanent_bans()
            
            # Remove from active list
            if id_num in self.active_ids:
                del self.active_ids[id_num]
            
            # Free user from submission tracking
            if username in self.user_submissions:
                self.user_submissions[username].discard(id_num)
            
            frame.destroy()
            print(f"[PERMA-BAN] ID {id_num} by {username} - Reason: {reason}")
            
            # Process next ID from waiting queue
            self.process_next_in_queue()
            
            self.update_status()
    
    def process_next_in_queue(self):
        """Process the next ID from the waiting queue if there's room"""
        if self.waiting_queue and len(self.active_ids) < self.MAX_VISIBLE_IDS:
            # Get next ID from queue (FIFO)
            id_num, username = self.waiting_queue.pop(0)
            
            # Add to active list
            self.active_ids[id_num] = username
            self.user_submissions[username].add(id_num)
            self.add_id_to_gui(id_num, username)
            
            print(f"[QUEUE→ACTIVE] ID {id_num} by {username} - moved from queue to display")
            self.update_queue_display()
    
    def update_queue_display(self):
        """Update the queue counter display - with full 'Queue:' text"""
        queue_count = len(self.waiting_queue)
        
        if queue_count == 0:
            self.queue_label.config(
                text="Queue: 0",
                bg='#2d2d2d',
                fg='#888888'
            )
        else:
            self.queue_label.config(
                text=f"Queue: {queue_count}",
                bg='#ff6600',
                fg='#ffffff'
            )
    
    def update_status(self):
        """Update status bar - compact version"""
        active = len(self.active_ids)
        queued = len(self.waiting_queue)
        self.status_label.config(
            text=f"{active}/10 • Queue: {queued}"
        )
    
    def process_comment(self, username, message):
        """Extract and process IDs from a comment"""
        # Check for queue position command
        if message.strip().lower() in ['.queue', '!queue', 'queue', '.q', '!q']:
            self.show_queue_position(username)
            return
        
        # Find all potential IDs in the message
        matches = self.id_pattern.findall(message)
        
        if not matches:
            return  # No IDs found, ignore
        
        for id_num in matches:
            # PAUSE CHECK - reject all incoming IDs when paused
            if self.paused:
                print(f"[PAUSED - REJECTED] ID {id_num} by @{username} - Queue is closed!")
                continue
            
            # Check permanent ban list
            if id_num in self.permanent_bans:
                ban_info = self.permanent_bans[id_num]
                print(f"[BLOCKED - PERMA] ID {id_num} by @{username}")
                print(f"  └─ Banned on {ban_info['date']}")
                print(f"  └─ Reason: {ban_info['reason']}")
                print(f"  └─ Originally banned user: {ban_info['banned_by']}")
                continue
            
            # Check temp block list
            if id_num in self.temp_blocked:
                print(f"[BLOCKED - SESSION] ID {id_num} by @{username} (deleted earlier this stream)")
                continue
            
            # Check if ID already in active list
            if id_num in self.active_ids:
                existing_user = self.active_ids[id_num]
                print(f"[DUPLICATE ID] ID {id_num} by @{username} - already ACTIVE (submitted by @{existing_user})")
                continue
            
            # Check if ID already in waiting queue
            for qid, quser in self.waiting_queue:
                if qid == id_num:
                    print(f"[DUPLICATE ID] ID {id_num} by @{username} - already in queue (submitted by @{quser})")
                    break
            else:
                # ID not in queue, continue checking
                pass
            
            if any(qid == id_num for qid, quser in self.waiting_queue):
                continue  # Already logged above
            
            # Check if user already submitted an ID that's still active
            user_active_id = None
            for existing_id, existing_user in self.active_ids.items():
                if existing_user == username:
                    user_active_id = existing_id
                    break
            
            if user_active_id:
                print(f"[USER LIMIT] @{username} tried to submit {id_num} but already has ID {user_active_id} ACTIVE")
                continue
            
            # Check if user already has ID in waiting queue
            user_queued_id = None
            for qid, quser in self.waiting_queue:
                if quser == username:
                    user_queued_id = qid
                    break
            
            if user_queued_id:
                print(f"[USER LIMIT] @{username} tried to submit {id_num} but already has ID {user_queued_id} in queue")
                continue
            
            # All checks passed - add ID
            if len(self.active_ids) < self.MAX_VISIBLE_IDS:
                # Add to active list immediately
                self.active_ids[id_num] = username
                self.user_submissions[username].add(id_num)
                self.add_id_to_gui(id_num, username)
                print(f"✅ [ACCEPTED - ACTIVE] ID {id_num} by @{username}")
            else:
                # Add to waiting queue
                self.waiting_queue.append((id_num, username))
                self.user_submissions[username].add(id_num)
                position = len(self.waiting_queue)
                print(f"✅ [ACCEPTED - QUEUED] ID {id_num} by @{username} - position #{position}")
                self.update_queue_display()
            
            self.update_status()
    
    def show_queue_position(self, username):
        """Show user's position in queue (console only - TikTok doesn't support DMs)"""
        # Check if user has ID in active list
        for id_num, user in self.active_ids.items():
            if user == username:
                print(f"[QUEUE CHECK] @{username} - Your ID {id_num} is ACTIVE (being played)")
                return
        
        # Check if user has ID in waiting queue
        for position, (id_num, user) in enumerate(self.waiting_queue, start=1):
            if user == username:
                print(f"[QUEUE CHECK] @{username} - Your ID {id_num} is at position #{position} in queue ({len(self.waiting_queue)} total waiting)")
                return
        
        # User has no ID in system
        print(f"[QUEUE CHECK] @{username} - You have no ID in the queue. Submit one to join!")
    
    async def on_connect(self, event: ConnectEvent):
        """Handle connection to TikTok Live"""
        print(f"[CONNECTED] Connected to @{event.unique_id}")
        self.status_label.config(text=f"Live: @{event.unique_id}")
    
    async def on_comment(self, event: CommentEvent):
        """Handle incoming chat comments"""
        try:
            # Fixed version - use event.user_info.username
            user_name = event.user_info.username
            message = event.comment
            
            # Process in main thread to avoid GUI issues
            self.root.after(0, lambda: self.process_comment(user_name, message))
            
        except Exception as comment_error:
            print(f"[ERROR] Failed to process comment: {comment_error}")
            import traceback
            traceback.print_exc()
    
    def start_monitoring(self, tiktok_user):
        """Start monitoring a TikTok live stream"""
        print(f"[SYSTEM] Starting monitor for @{tiktok_user}")
        
        # Initialize TikTok client
        self.client = TikTokLiveClient(unique_id=f"@{tiktok_user}")
        
        # Add event handlers
        self.client.on(ConnectEvent, self.on_connect)
        self.client.on(CommentEvent, self.on_comment)
        
        # Start client
        self.client.run()
    
    def run(self, tiktok_user):
        """Main run loop"""
        import threading
        
        # Start TikTok monitoring in separate thread
        monitor_thread = threading.Thread(
            target=self.start_monitoring,
            args=(tiktok_user,),
            daemon=True
        )
        monitor_thread.start()
        
        # Run GUI main loop
        self.root.mainloop()


if __name__ == "__main__":
    print("=" * 60)
    print("TikTok Live ID Monitor")
    print("=" * 60)
    print("\nFeatures:")
    print("  ✓ Monitors chat for 4-9 digit IDs")
    print("  ✓ Max 10 visible IDs with queue system")
    print("  ✓ Queue position command: .queue or !queue")
    print("  ✓ Prevents duplicate IDs")
    print("  ✓ Prevents spam from same user")
    print("  ✓ Temporary session blocks (X button) - PERSISTED")
    print("  ✓ Permanent bans with reasons (B button)")
    print("  ✓ Copy ID to clipboard (C button)")
    print("  ✓ Ban persistence across restarts")
    print("  ✓ Enhanced logging for debugging")
    print("\n" + "=" * 60)
    
    # Create and run monitor
    monitor = IDMonitor()
    
    # Get TikTok username AFTER temp blocks prompt
    tiktok_username = input("\nEnter your TikTok username (without @): ").strip()
    
    if not tiktok_username:
        print("[ERROR] Username required!")
        exit(1)
    
    try:
        monitor.run(tiktok_username)
    except KeyboardInterrupt:
        print("\n[SYSTEM] Shutting down...")
        monitor.save_temp_blocks()  # Save on exit
    except Exception as main_error:
        print(f"\n[ERROR] {main_error}")
        import traceback
        traceback.print_exc()
        monitor.save_temp_blocks()  # Save on crash
