"""Meeting-location adapters: turn a chosen location into join details.

Today each video provider uses the professional's own standing meeting room link (Zoom
personal room, Teams meeting link, Google Meet link) configured in their scheduling profile.
When no link is configured, booking still succeeds and an automatic task reminds the
professional to send the link — the client is never left without a way to join.

Per-meeting links via provider APIs (Microsoft Graph `onlineMeetings`, Zoom Meetings API,
Google Calendar `conferenceData`) plug in here behind the same `create_meeting` signature once
OAuth connections exist; no caller changes.
"""

from dataclasses import dataclass

from .models import LocationType, SchedulingProfile

VIDEO_LINK_FIELDS = {
    LocationType.TEAMS: "teams_link",
    LocationType.ZOOM: "zoom_link",
    LocationType.GOOGLE_MEET: "google_meet_link",
}


@dataclass(frozen=True)
class MeetingDetails:
    location_detail: str
    join_url: str = ""
    needs_manual_link: bool = False


def create_meeting(
    *, profile: SchedulingProfile, location_type: str, client_phone: str, host_name: str
) -> MeetingDetails:
    label = LocationType(location_type).label
    if location_type in VIDEO_LINK_FIELDS:
        link = getattr(profile, VIDEO_LINK_FIELDS[location_type])
        if link:
            return MeetingDetails(location_detail=f"{label}: {link}", join_url=link)
        return MeetingDetails(
            location_detail=f"{label} — the joining link will be sent before the meeting.",
            needs_manual_link=True,
        )
    if location_type == LocationType.PHONE:
        return MeetingDetails(location_detail=f"{host_name} will call you at {client_phone}.")
    if location_type == LocationType.IN_PERSON:
        return MeetingDetails(location_detail=profile.office_address or "Office address to follow.")
    return MeetingDetails(location_detail=label)
