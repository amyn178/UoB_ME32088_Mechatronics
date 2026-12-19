"""
This script detects ArUco markers and estimates their poses using camera calibration values.
It displays the original image and the image with detected markers and their poses.
It requires OpenCV 4.7 or newer, including OpenCV 5, and uses ArucoDetector and cv2.solvePnP
(the older aruco.detectMarkers and aruco.estimatePoseSingleMarkers functions do not exist in OpenCV 5).

@author: ioannisgeorgilas
"""

import struct
import cv2
import cv2.aruco as aruco
import logging
import numpy as np
import time # We will use this to ensure a steady processing rate
# First we import our libraries
import socket   # This library will allow you to communicate over the network
import logging

#set the logging level to INFO
logging.basicConfig(level=logging.INFO)
"""
# This is the IP address of the machine that the data will be send to
#TCP_IP = "138.38.229.102"
#UDP_IP = "138.38.229.102" # big pi
UDP_IP = "138.38.226.156" # small pi

# This is the REMOTE port of the Server that we are sending the data to
#TCP_PORT = 25000

# This is the REMOTE port the machine will reply on (on that machine this is the value for the LOCAL port)
UDP_PORT = 50001
# Create the socket for the TCP communication
#s = socket.socket(socket.AF_INET,        # Family of addresses, in this case IP type 
                     #socket.SOCK_STREAM)    # What protocol to use, in this case TCP (streamed communications)
#logging.info('Socket successfully created')


# Create the socket for the UDP communication
sock = socket.socket(socket.AF_INET,    # Family of addresses, in this case IP type 
                     socket.SOCK_DGRAM) # What protocol to use, in this case UDP (datagram)

# Establish the connection with the remote Server using their IP and the port                                       
#s.connect((TCP_IP, TCP_PORT))
#logging.info('Connected')
"""
# Load the camera calibration values
camera_calibration = np.load('Sample_Calibration.npz')
CM=camera_calibration['CM'] #camera matrix
dist_coef=camera_calibration['dist_coef']# distortion coefficients from the camera
logging.info("Loaded camera calibration from Sample_Calibration.npz")

# Define the ArUco dictionary and parameters
marker_size = 40 # the real size of the printed marker in mm
aruco_dict = aruco.getPredefinedDictionary(aruco.DICT_4X4_50)
parameters = aruco.DetectorParameters()
detector = aruco.ArucoDetector(aruco_dict, parameters)

# The 3D position (in mm) of the 4 corners of a marker, in the marker's own coordinate system (origin in the centre).
# The order is the same as the corners returned by the detector: top-left, top-right, bottom-right, bottom-left
half = marker_size / 2
marker_points = np.array([[-half, half, 0], [half, half, 0], [half, -half, 0], [-half, -half, 0]], dtype=np.float32)

# Define a processing rate in milliseconds (e.g., 0.25 means 4 frames per second).
processing_period = 0.1

# Select "auto" or "manual". Manual mode remains independent of ArUco targets.
mode = "auto"
state = 0  # State 2 means a target is selected; state 1 means it was achieved.
achieved = 0  # Placeholder: update this from the TCP receiver when it is added.
codesAchieved = []
codeAim = None
ball_marker_id = 12

# Create two OpenCV named windows
cv2.namedWindow("Frame", cv2.WINDOW_AUTOSIZE)
cv2.namedWindow("Gray", cv2.WINDOW_AUTOSIZE)

# Position the windows next to each other
cv2.moveWindow("Gray", 640, 100)
cv2.moveWindow("Frame", 0, 100)

# Start capturing video
cap = cv2.VideoCapture(0) # 0 for laptop camera, 1 for usb camera
if not cap.isOpened():
    logging.error("Could not open camera 1")
    raise SystemExit(1)
logging.info("Camera 1 opened")

# Set the starting time
start_time = time.time()
fps = 0
last_logged_marker_ids = None

while True:
    # Capture frame-by-frame
    ret, frame = cap.read()
    if not ret:
        logging.error("Could not read a frame from camera 1; exiting")
        break

    frame_height, frame_width = frame.shape[:2]
    fx, fy = CM[0, 0], CM[1, 1]
    cx, cy = CM[0, 2], CM[1, 2]

    # Convert frame to grayscale
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    cv2.imshow('Gray', gray)

    # Detect markers
    corners, ids, rejectedImgPoints = detector.detectMarkers(gray)
    marker_ids = tuple(sorted(int(marker_id) for marker_id in ids.flatten())) if ids is not None else ()
    if marker_ids != last_logged_marker_ids:
        if marker_ids:
            logging.info("Detected ArUco marker IDs: %s", marker_ids)
        elif last_logged_marker_ids:
            logging.info("No ArUco markers detected")
        last_logged_marker_ids = marker_ids

    #define variables
    tx = 0.0
    ty = 0.0
    tz = 0.0
    marker_id = -1
    alpha = 0.0
    marker_tx = 0.0
    marker_ty = 0.0
    marker_tz = 0.0
    marker_alpha = 0.0
    tx_simulink = 0
    alpha_simulink = 0
    # Store each detected marker's frame-centred position and angle for auto mode.
    marker_poses = {}

    # If markers are detected
    # (when nothing is detected ids is None in OpenCV 4 but an empty array in OpenCV 5, so we check the corners)
    if len(corners) > 0:
        # Draw detected markers
        frame = aruco.drawDetectedMarkers(frame, corners, ids)

        # Estimate the pose of each marker from its 4 detected corners
        closest_abs_x = float("inf")
        for i in range(len(corners)):
            ok, rvec, tvec = cv2.solvePnP(marker_points, corners[i], CM, dist_coef, flags=cv2.SOLVEPNP_IPPE_SQUARE)
            if ok:
                marker_tx, marker_ty, marker_tz = tvec.ravel()
                marker_tx += (cx - frame_width / 2) * marker_tz / fx
                marker_ty += (cy - frame_height / 2) * marker_tz / fy
                marker_alpha = np.degrees(np.arctan2(marker_ty, marker_tx))
                detected_marker_id = ids[i].item()
                marker_poses[detected_marker_id] = (
                    marker_tx, marker_ty, marker_tz, marker_alpha
                )
                print(f"Marker ID {detected_marker_id}: frame-centred X = {marker_tx:.1f}, Y = {marker_ty:.1f}, Z = {marker_tz:.1f} mm: angle = {marker_alpha:.1f} degrees")
                # Draw axis for each marker (axis length 10 mm)
                frame = cv2.drawFrameAxes(frame, CM, dist_coef, rvec, tvec, 10)

                if abs(marker_tx) < closest_abs_x:
                    tx, ty, tz = marker_tx, marker_ty, marker_tz
                    alpha = marker_alpha
                    tx_simulink = tx*10
                    alpha_simulink = alpha*10
                    marker_id = detected_marker_id
                    closest_abs_x = abs(marker_tx)

    if mode == "auto":
        # Record the completed target, then wait until the next frame to choose another.
        if achieved == 1 and codeAim is not None:
            if codeAim not in codesAchieved:
                codesAchieved.append(codeAim)
            if state != 1:
                state = 1
                print(f"State: {state}")
            codeAim = None
            achieved = 0
        elif achieved == 0 and codeAim is None and ball_marker_id in marker_poses:
            # Compare 3D positions and ignore the ball marker and already achieved markers.
            eligible_distances = {
                detected_id: np.linalg.norm(
                    np.array(marker_poses[detected_id][:3])
                    - np.array(marker_poses[ball_marker_id][:3])
                )
                for detected_id in marker_poses
                if detected_id != ball_marker_id
                and detected_id not in codesAchieved
            }
            if eligible_distances:
                codeAim = min(eligible_distances, key=eligible_distances.get)
                state = 2
                print(f"codeAim: {codeAim}")
                print(f"State: {state}")

        # Calculate the target bearing from ID 12's position, not the frame centre.
        if achieved == 0 and codeAim in marker_poses and ball_marker_id in marker_poses:
            relative_x = marker_poses[codeAim][0] - marker_poses[ball_marker_id][0]
            relative_y = marker_poses[codeAim][1] - marker_poses[ball_marker_id][1]
            angle_to_codeAim = np.degrees(np.arctan2(relative_y, relative_x))
            print(f"Angle from ID {ball_marker_id} to codeAim {codeAim}: {angle_to_codeAim:.1f} degrees")

    # Add the frame rate to the image
    cv2.putText(frame, f"CAMERA FPS: {fps:.2f}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
    cv2.putText(frame, f"PROCESSING FPS: {1/processing_period:.2f}", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

    # Display the resulting frame
    cv2.imshow('Frame', frame)
    key = cv2.waitKey(1) & 0xFF
    if key in (ord('q'), ord('Q')):
        break

    # Ensure a steady processing rate
    elapsed_time = time.time() - start_time
    fps = 1 / elapsed_time
    if elapsed_time < processing_period:
        time.sleep(processing_period - elapsed_time)
    start_time = time.time()
    """
    # Send tx, alpha, marker_id and user_input as four int16 to keep the sign (2 bytes each (8 bytes total)).
    data = struct.pack("<4h", int(tx_simulink), int(alpha_simulink), int(marker_id), int(user_input))
    sock.sendto(data, (UDP_IP, UDP_PORT))
    """
# When everything is done, release the capture and close windows
cap.release()
cv2.destroyAllWindows()
#logging.info("UDP socket closed")
logging.info("Camera capture stopped")