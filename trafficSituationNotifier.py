import json
import os
import sys
from datetime import datetime
from http import HTTPStatus

from config.config import (
    COLOR_GREEN,
    COLOR_RED,
    DESTINATION,
    DETOUR_SAVINGS_THRESHOLD_MIN,
    HEAVY_TRAFFIC_DELAY_MIN,
    ORIGIN,
    PHILIPPINE_TIME,
)
from config.googleData import get_route_data, get_static_map
from helpers.callService import NotifierError, RequestOptions, ServiceError, call_service
from helpers.formatTravelTime import format_travel_time
from helpers.parseDuration import parse_duration

EXIT_SUCCESS = 0
EXIT_FAILURE = 1
MAP_FILENAME = "route.png"


def load_map(polyline: str) -> bytes | None:
    try:
        return get_static_map(polyline, ORIGIN["lat"], ORIGIN["lng"], DESTINATION["lat"], DESTINATION["lng"])
    except ServiceError as e:
        print(f"The map could not be loaded. {e}")
        return None


def send_message(webhook_url: str, content: str, embed: dict[str, object], route_map: bytes | None) -> bool:
    # A followed redirect turns the POST into a GET, which succeeds without sending the message
    options: RequestOptions = {"allow_redirects": False}
    if route_map is None:
        options["json"] = {"content": content, "embeds": [embed]}
    else:
        embed_with_map = {**embed, "image": {"url": f"attachment://{MAP_FILENAME}"}}
        payload = {"content": content, "embeds": [embed_with_map]}
        options["files"] = {
            "payload_json": (None, json.dumps(payload), "application/json"),
            "files[0]": (MAP_FILENAME, route_map, "image/png"),
        }

    response = call_service("Discord", "POST", webhook_url, options)
    if HTTPStatus.OK <= response.status_code < HTTPStatus.MULTIPLE_CHOICES:
        print("Traffic update sent successfully.")
        return True
    print(f"Failed to send traffic update. Status code: {response.status_code}")
    print(f"Response: {response.text}")
    return False


def main() -> int:
    webhook_url = os.getenv("DISCORD_WEBHOOK_URL")

    if not webhook_url:
        print("❌ ERROR: Discord Webhook URL is missing or None.")
        print("Double check your GitHub Secret name is 'DISCORD_WEBHOOK_URL'")
        return EXIT_FAILURE

    try:
        # 1. Fetch Data for all modes
        drive_data = get_route_data("DRIVE", alternatives=True)
        moto_data = get_route_data("TWO_WHEELER")
        transit_data = get_route_data("TRANSIT")

        # 2. Process Driving Data (Main Route)
        if not drive_data.get("routes"):
            print("Error: No routes found.")
            return EXIT_FAILURE

        main_route = drive_data["routes"][0]
        drive_time_min = parse_duration(main_route.get("duration"))
        static_time_min = parse_duration(main_route.get("staticDuration"))

        traffic_delay = drive_time_min - static_time_min
        is_heavy_traffic = traffic_delay > HEAVY_TRAFFIC_DELAY_MIN

        # 3. Process Other Modes
        moto_time_min = (
            parse_duration(moto_data["routes"][0].get("duration")) if moto_data.get("routes") else "N/A"
        )
        transit_time_min = (
            parse_duration(transit_data["routes"][0].get("duration")) if transit_data.get("routes") else "N/A"
        )

        # 4. Format Times
        formatted_drive = format_travel_time(drive_time_min)
        formatted_moto = format_travel_time(moto_time_min)
        formatted_transit = format_travel_time(transit_time_min)

        # 5. Check for Better Routes (Detours)
        better_route_msg = ""
        shown_route = main_route

        if len(drive_data["routes"]) > 1:
            for alt_route in drive_data["routes"][1:]:
                alt_time = parse_duration(alt_route.get("duration"))
                time_saved = drive_time_min - alt_time

                if time_saved >= DETOUR_SAVINGS_THRESHOLD_MIN:
                    better_route_msg = (
                        f"\n**ALTERNATIVE ROUTE FOUND!**\n"
                        f"Please be advised to take an alternate route that saves **{time_saved} minutes**.\n"
                        f"(Travel time: {alt_time} mins)"
                    )
                    shown_route = alt_route
                    break

        route_map = load_map(shown_route["polyline"]["encodedPolyline"])

        # 6. Construct Discord Message
        current_time = datetime.now(PHILIPPINE_TIME).strftime("%B %d, %Y %I:%M %p")

        traffic_status_msg = ""
        header_emoji = "🔴" if is_heavy_traffic else "🟢"
        if is_heavy_traffic:
            traffic_status_msg = (
                "⚠️ **HEAVY TRAFFIC DETECTED**\n"
                f"Current traffic conditions are adding around {traffic_delay} minutes of delay "
                "compared to free-flow traffic."
            )

        message_content = f"""
>>> ## {header_emoji} Traffic Situation Advisory
**Date:** *{current_time}*
**Route:** Home (H) ➡️ Office (O)

**Estimated Travel Times:**
- 🏍️ **Motorcycle:** `{formatted_moto}`
- 🚗 **Car:** `{formatted_drive}`
- 🚌 **Commute:** `{formatted_transit}`

{traffic_status_msg}
{better_route_msg}
"""

        embed: dict[str, object] = {
            "title": "Home to JEG Tower Route",
            "color": COLOR_RED if is_heavy_traffic else COLOR_GREEN,
        }
        is_sent = send_message(webhook_url, message_content, embed, route_map)

    except NotifierError as e:
        print(f"Error running script: {e}")
        return EXIT_FAILURE
    except Exception as e:  # noqa: BLE001 - whatever goes wrong, the job's log has to say it
        print(f"Error running script: {type(e).__name__}")
        return EXIT_FAILURE

    return EXIT_SUCCESS if is_sent and route_map is not None else EXIT_FAILURE


if __name__ == "__main__":
    sys.exit(main())
