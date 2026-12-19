"""
Detect ArUco markers and estimate their poses using camera calibration values.
The module can be imported to call get_marker_angle(marker_id) for one frame,
or run directly to continuously track a requested marker.
"""

import logging
from pathlib import Path
import time

import cv2
import cv2.aruco as aruco
import numpy as np


CAMERA_INDEX = 0
MARKER_SIZE = 40
PROCESSING_PERIOD = 0.25


def _load_aruco_setup():
    calibration_path = Path(__file__).with_name("Sample_Calibration.npz")
    camera_calibration = np.load(calibration_path)
    camera_matrix = camera_calibration["CM"]
    dist_coef = camera_calibration["dist_coef"]
    logging.info("Loaded camera calibration from %s", calibration_path)

    aruco_dict = aruco.getPredefinedDictionary(aruco.DICT_4X4_50)
    parameters = aruco.DetectorParameters()
    detector = aruco.ArucoDetector(aruco_dict, parameters)

    half = MARKER_SIZE / 2
    marker_points = np.array(
        [[-half, half, 0], [half, half, 0], [half, -half, 0], [-half, -half, 0]],
        dtype=np.float32,
    )
    return camera_matrix, dist_coef, detector, marker_points


def get_marker_angle(marker_id):
    """Return the requested marker's angle from one camera frame, or None if absent."""
    camera_matrix, dist_coef, detector, marker_points = _load_aruco_setup()
    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        cap.release()
        raise RuntimeError(f"Could not open camera {CAMERA_INDEX}")

    try:
        ret, frame = cap.read()
        if not ret:
            raise RuntimeError(f"Could not read a frame from camera {CAMERA_INDEX}")

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        corners, ids, _ = detector.detectMarkers(gray)
        if ids is None:
            return None

        matching_indices = np.flatnonzero(ids.flatten() == int(marker_id))
        if matching_indices.size == 0:
            return None

        index = int(matching_indices[0])
        ok, _, tvec = cv2.solvePnP(
            marker_points,
            corners[index],
            camera_matrix,
            dist_coef,
            flags=cv2.SOLVEPNP_IPPE_SQUARE,
        )
        if not ok:
            raise RuntimeError(f"Could not estimate pose for marker ID {marker_id}")

        _, ty, tz = tvec.ravel()
        if tz == 0:
            raise RuntimeError(f"Cannot calculate angle for marker ID {marker_id}: Z is zero")
        return float(np.degrees(np.arctan(ty / tz)))
    finally:
        cap.release()


def main(marker_id, angle_callback=None):
    marker_id = int(marker_id)
    logging.basicConfig(level=logging.INFO)
    camera_matrix, dist_coef, detector, marker_points = _load_aruco_setup()

    cv2.namedWindow("Frame", cv2.WINDOW_AUTOSIZE)
    cv2.namedWindow("Gray", cv2.WINDOW_AUTOSIZE)
    cv2.moveWindow("Gray", 640, 100)
    cv2.moveWindow("Frame", 0, 100)

    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        cap.release()
        raise RuntimeError(f"Could not open camera {CAMERA_INDEX}")
    logging.info("Camera %s opened", CAMERA_INDEX)

    start_time = time.time()
    fps = 0
    last_logged_marker_ids = None

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                logging.error("Could not read a frame from camera %s; exiting", CAMERA_INDEX)
                break

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            cv2.imshow("Gray", gray)

            corners, ids, _ = detector.detectMarkers(gray)
            marker_ids = tuple(sorted(int(marker_id) for marker_id in ids.flatten())) if ids is not None else ()
            if marker_ids != last_logged_marker_ids:
                if marker_ids:
                    logging.info("Detected ArUco marker IDs: %s", marker_ids)
                elif last_logged_marker_ids:
                    logging.info("No ArUco markers detected")
                last_logged_marker_ids = marker_ids

            if len(corners) > 0:
                frame = aruco.drawDetectedMarkers(frame, corners, ids)
                target_detected = False
                target_angle = None
                for i in range(len(corners)):
                    detected_marker_id = ids[i].item()
                    if detected_marker_id == marker_id:
                        target_detected = True

                    ok, rvec, tvec = cv2.solvePnP(
                        marker_points,
                        corners[i],
                        camera_matrix,
                        dist_coef,
                        flags=cv2.SOLVEPNP_IPPE_SQUARE,
                    )
                    if ok:
                        tx, ty, tz = tvec.ravel()
                        angle = float(np.degrees(np.arctan(ty / tz))) if tz != 0 else None
                        angle_output = f"{angle:.1f}" if angle is not None else "unavailable"
                        print(
                            f"Marker ID {detected_marker_id}: X = {tx:.1f}, "
                            f"Y = {ty:.1f}, Z = {tz:.1f} mm: "
                            f"angle = {angle_output} degrees"
                        )
                        if detected_marker_id == marker_id:
                            target_angle = angle
                        frame = cv2.drawFrameAxes(
                            frame, camera_matrix, dist_coef, rvec, tvec, 10
                        )
            else:
                target_detected = False
                target_angle = None

            if target_angle is not None:
                angle_text = f"Marker {marker_id} angle: {target_angle:.1f} degrees"
            elif target_detected:
                angle_text = f"Marker {marker_id}: pose unavailable"
            else:
                angle_text = f"Marker {marker_id}: not detected"
            print(angle_text)
            if angle_callback is not None:
                angle_callback(target_angle)
            cv2.putText(
                frame,
                angle_text,
                (10, 90),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 0),
                2,
            )

            cv2.putText(
                frame,
                f"CAMERA FPS: {fps:.2f}",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (0, 255, 0),
                2,
            )
            cv2.putText(
                frame,
                f"PROCESSING FPS: {1 / PROCESSING_PERIOD:.2f}",
                (10, 60),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (0, 255, 0),
                2,
            )
            cv2.imshow("Frame", frame)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

            elapsed_time = time.time() - start_time
            fps = 1 / elapsed_time
            if elapsed_time < PROCESSING_PERIOD:
                time.sleep(PROCESSING_PERIOD - elapsed_time)
            start_time = time.time()
    finally:
        cap.release()
        cv2.destroyAllWindows()
        logging.info("Camera capture stopped")

    return target_angle


if __name__ == "__main__":
    requested_marker_id = int(input("Enter the marker ID to track: "))
    main(requested_marker_id)
