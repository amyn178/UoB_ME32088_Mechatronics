"""Track a marker and receive its latest angle on every processed frame."""

from Open_CV_Base_Code import main

latest_angle = {"value": None}


def update_angle(angle):
    latest_angle["value"] = angle
    print(f"Angle variable now contains: {latest_angle['value']}")


main(1, angle_callback=update_angle)