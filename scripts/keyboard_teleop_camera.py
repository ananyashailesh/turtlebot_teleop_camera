#!/usr/bin/env python3
"""
keyboard_teleop_camera_with_snapshot.py

TurtleBot3 teleop with camera, custom messages, and SNAPSHOT CAPTURE.

Controls:
  w/s : forward / backward
  a/d : turn left / right
  q/e : rotate left / rotate right
  SPACE: stop
  z/x : decrease/increase linear speed
  c/v : decrease/increase angular speed
  m   : toggle message overlay
  p   : capture photo/snapshot
  r   : start/stop video recording
  h/? : show help
  Ctrl-C: quit

Features:
- Live camera feed with overlay
- Custom ROS messages
- SNAPSHOT CAPTURE: Save images with timestamp
- VIDEO RECORDING: Record video from robot camera
- Counter showing number of photos taken
"""

import rospy
from geometry_msgs.msg import Twist
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
from turtlebot_teleop_camera.msg import RobotStatus
import cv2
import sys
import select
import termios
import tty
import time
import rosgraph
import numpy as np
from datetime import datetime
import os

HELP_MSG = """
Keyboard Teleop for TurtleBot3 with Camera & Snapshot Feature

w/s : forward / backward
a/d : turn left / right
q/e : rotate left / rotate right
SPACE: stop
z/x : decrease/increase linear speed
c/v : decrease/increase angular speed
m   : toggle message overlay
p   : capture photo/snapshot
r   : start/stop video recording
h/? : show this help
Ctrl-C : quit

Current:
  linear speed = {lin:.2f} m/s
  angular speed = {ang:.2f} rad/s
"""

# Default speeds
LIN_SPEED = 0.20
ANG_SPEED = 0.60

# Camera settings
CAMERA_TOPIC = "/camera/rgb/image_raw"
WINDOW_NAME = "TurtleBot3 Camera Feed"

class TeleopWithCamera:
    def __init__(self):
        self.bridge = CvBridge()
        self.current_frame = None
        self.show_message = True
        self.custom_message = ">>> TURTLEBOT3 CAMERA SYSTEM <<<"
        self.sub_message = "Robot Control Active - Press 'p' for Photo"
        self.last_command = "Idle"
        
        # Snapshot features
        self.snapshot_count = 0
        self.last_snapshot_time = None
        self.recording = False
        self.video_writer = None
        self.video_filename = None
        
        # Create snapshots directory
        self.snapshot_dir = os.path.expanduser("~/turtlebot_snapshots")
        if not os.path.exists(self.snapshot_dir):
            os.makedirs(self.snapshot_dir)
            print(f"Created snapshot directory: {self.snapshot_dir}")
        
        # Subscribe to camera
        self.image_sub = rospy.Subscriber(CAMERA_TOPIC, Image, self.image_callback)
        
        # Publisher for custom status message
        self.status_pub = rospy.Publisher('/robot_status', RobotStatus, queue_size=10)
    
    def publish_status(self, command, lin_speed, ang_speed):
        """Publish custom RobotStatus message"""
        status_msg = RobotStatus()
        status_msg.custom_message = self.custom_message
        status_msg.command = command
        status_msg.linear_speed = lin_speed
        status_msg.angular_speed = ang_speed
        status_msg.message_enabled = self.show_message
        self.status_pub.publish(status_msg)
        
        # Print to terminal
        print(f"[STATUS] {status_msg.custom_message} | Command: {status_msg.command} | "
              f"Lin: {status_msg.linear_speed:.2f} | Ang: {status_msg.angular_speed:.2f}")
        
    def image_callback(self, msg):
        try:
            # Convert ROS Image to OpenCV format
            self.current_frame = self.bridge.imgmsg_to_cv2(msg, "bgr8")
            
            # If recording, write frame to video
            if self.recording and self.video_writer is not None:
                self.video_writer.write(self.current_frame)
                
        except Exception as e:
            rospy.logerr(f"Error converting image: {e}")
    
    def capture_snapshot(self):
        """Capture and save a snapshot"""
        if self.current_frame is not None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{self.snapshot_dir}/snapshot_{timestamp}.jpg"
            
            cv2.imwrite(filename, self.current_frame)
            self.snapshot_count += 1
            self.last_snapshot_time = time.time()
            
            print(f"✓ Snapshot saved: {filename}")
            print(f"  Total snapshots: {self.snapshot_count}")
            return True
        else:
            print("✗ No camera frame available!")
            return False
    
    def toggle_recording(self):
        """Start or stop video recording"""
        if not self.recording:
            # Start recording
            if self.current_frame is not None:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                self.video_filename = f"{self.snapshot_dir}/video_{timestamp}.avi"
                
                # Get frame dimensions
                height, width = self.current_frame.shape[:2]
                
                # Create video writer (codec: XVID, fps: 20)
                fourcc = cv2.VideoWriter_fourcc(*'XVID')
                self.video_writer = cv2.VideoWriter(
                    self.video_filename, fourcc, 20.0, (width, height)
                )
                
                self.recording = True
                print(f"🔴 Recording started: {self.video_filename}")
            else:
                print("✗ No camera frame available!")
        else:
            # Stop recording
            self.recording = False
            if self.video_writer is not None:
                self.video_writer.release()
                self.video_writer = None
                print(f"⬛ Recording stopped: {self.video_filename}")
    
    def display_frame(self, lin_speed, ang_speed):
        if self.current_frame is not None:
            frame = self.current_frame.copy()
            
            if self.show_message:
                # Add semi-transparent overlay at top
                overlay = frame.copy()
                cv2.rectangle(overlay, (0, 0), (frame.shape[1], 180), (0, 0, 0), -1)
                cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)
                
                # Add main custom message (large and centered)
                font = cv2.FONT_HERSHEY_SIMPLEX
                text_size = cv2.getTextSize(self.custom_message, font, 0.9, 3)[0]
                text_x = (frame.shape[1] - text_size[0]) // 2
                cv2.putText(frame, self.custom_message, (text_x, 35), 
                           font, 0.9, (0, 255, 255), 3)
                
                # Add subtitle message
                cv2.putText(frame, self.sub_message, (10, 65), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
                
                # Add status info
                cv2.putText(frame, f"Command: {self.last_command}", (10, 95), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                cv2.putText(frame, f"Speed -> Linear: {lin_speed:.2f} m/s | Angular: {ang_speed:.2f} rad/s", 
                           (10, 125), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                
                # Add snapshot counter
                cv2.putText(frame, f"Photos: {self.snapshot_count}", (10, 155), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (100, 255, 255), 2)
                
                # Show recording indicator
                if self.recording:
                    cv2.circle(frame, (frame.shape[1] - 30, 30), 15, (0, 0, 255), -1)
                    cv2.putText(frame, "REC", (frame.shape[1] - 70, 40), 
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
                
                # Show snapshot flash effect
                if self.last_snapshot_time and (time.time() - self.last_snapshot_time < 0.3):
                    flash_overlay = frame.copy()
                    flash_overlay.fill(255)
                    alpha = 0.3 * (1 - (time.time() - self.last_snapshot_time) / 0.3)
                    cv2.addWeighted(flash_overlay, alpha, frame, 1 - alpha, 0, frame)
            
            cv2.imshow(WINDOW_NAME, frame)
            cv2.waitKey(1)
        else:
            # Show placeholder if no camera feed
            placeholder = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(placeholder, "Waiting for camera feed...", (120, 240), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
            cv2.imshow(WINDOW_NAME, placeholder)
            cv2.waitKey(1)

def is_tty():
    return sys.stdin.isatty()

def get_key(timeout=0.1):
    """Non-blocking single-key read with timeout (returns '' on timeout)."""
    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        rlist, _, _ = select.select([fd], [], [], timeout)
        if rlist:
            ch = sys.stdin.read(1)
            return ch
        return ''
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)

def wait_for_ros_master(timeout=10.0):
    """Wait up to `timeout` seconds for ROS master to be available."""
    t0 = time.time()
    master = rosgraph.Master('/keyboard_teleop_camera')
    while time.time() - t0 < timeout:
        try:
            master.getPid()
            return True
        except Exception:
            time.sleep(0.2)
    return False

def main():
    tty_ok = is_tty()
    print("=== TurtleBot3 Camera System with Snapshot Feature ===")
    if not tty_ok:
        print("[WARN] stdin is not a TTY. Run this node in an interactive terminal to accept key presses.")

    print("Checking for ROS master ({}s timeout)...".format(10.0))
    master_found = wait_for_ros_master(10.0)
    if master_found:
        print("ROS master detected.")
    else:
        print("[WARN] ROS master NOT detected within timeout. The node will still run and attempt to connect.")

    # init node
    rospy.init_node('keyboard_teleop_camera', anonymous=False)
    pub = rospy.Publisher('/cmd_vel', Twist, queue_size=1)
    
    # Initialize camera handler
    camera_handler = TeleopWithCamera()
    
    # Create OpenCV window
    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)

    lin = LIN_SPEED
    ang = ANG_SPEED
    print(HELP_MSG.format(lin=lin, ang=ang))
    print(f"Snapshots will be saved to: {camera_handler.snapshot_dir}")

    rate = rospy.Rate(10)  # Hz

    try:
        while not rospy.is_shutdown():
            # Display camera feed
            camera_handler.display_frame(lin, ang)
            
            if not tty_ok:
                time.sleep(0.5)
                continue

            key = get_key(timeout=0.1)
            twist = Twist()
            dirty = False

            if key == 'w':
                twist.linear.x = lin
                dirty = True
                camera_handler.last_command = "Forward"
                camera_handler.publish_status("Forward", lin, 0.0)
            elif key == 's':
                twist.linear.x = -lin
                dirty = True
                camera_handler.last_command = "Backward"
                camera_handler.publish_status("Backward", -lin, 0.0)
            elif key == 'a':
                twist.angular.z = ang * 0.6
                dirty = True
                camera_handler.last_command = "Turn Left"
                camera_handler.publish_status("Turn Left", 0.0, ang * 0.6)
            elif key == 'd':
                twist.angular.z = -ang * 0.6
                dirty = True
                camera_handler.last_command = "Turn Right"
                camera_handler.publish_status("Turn Right", 0.0, -ang * 0.6)
            elif key == 'q':
                twist.angular.z = ang
                dirty = True
                camera_handler.last_command = "Rotate Left"
                camera_handler.publish_status("Rotate Left", 0.0, ang)
            elif key == 'e':
                twist.angular.z = -ang
                dirty = True
                camera_handler.last_command = "Rotate Right"
                camera_handler.publish_status("Rotate Right", 0.0, -ang)
            elif key == ' ':
                twist = Twist()
                dirty = True
                camera_handler.last_command = "STOP"
                camera_handler.publish_status("STOP", 0.0, 0.0)
            elif key == 'p':
                # Capture snapshot
                camera_handler.capture_snapshot()
            elif key == 'r':
                # Toggle recording
                camera_handler.toggle_recording()
            elif key == 'z':
                lin = max(0.01, lin - 0.01)
                print("Linear speed decreased: {:.3f} m/s".format(lin))
            elif key == 'x':
                lin += 0.01
                print("Linear speed increased: {:.3f} m/s".format(lin))
            elif key == 'c':
                ang = max(0.05, ang - 0.05)
                print("Angular speed decreased: {:.3f} rad/s".format(ang))
            elif key == 'v':
                ang += 0.05
                print("Angular speed increased: {:.3f} rad/s".format(ang))
            elif key == 'm':
                camera_handler.show_message = not camera_handler.show_message
                status = "ON" if camera_handler.show_message else "OFF"
                print(f"Message overlay: {status}")
            elif key in ['h', '?']:
                print(HELP_MSG.format(lin=lin, ang=ang))
            elif key == '':
                pass
            else:
                pass

            if dirty:
                pub.publish(twist)

            rate.sleep()

    except (rospy.ROSInterruptException, KeyboardInterrupt):
        pass
    finally:
        # Stop recording if active
        if camera_handler.recording:
            camera_handler.toggle_recording()
        
        # attempt clean stop
        try:
            pub.publish(Twist())
        except Exception:
            pass
        cv2.destroyAllWindows()
        print(f"\nShutting down. Total snapshots captured: {camera_handler.snapshot_count}")
        print(f"Files saved in: {camera_handler.snapshot_dir}")

if __name__ == "__main__":
    main()