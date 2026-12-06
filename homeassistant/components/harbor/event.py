"""Event entities for Harbor."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, override

from harbor.events import (
    AudioClassificationUpdate,
    CameraEventUpdate,
    MotionDetectedUpdate,
    NoiseDetectedUpdate,
)

from homeassistant.components.event import (
    EventDeviceClass,
    EventEntity,
    EventEntityDescription,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HarborConfigEntry, HarborCoordinator
from .entity import HarborEntity

PARALLEL_UPDATES = 0

CRY_CLASSIFICATION = "cry"
ATTR_VOLUME_DECIBELS = "volume_decibels"


def _cry_attributes(event: AudioClassificationUpdate) -> dict[str, Any] | None:
    """Return the attributes of a cry, or None for any other classification.

    The event's ``labels`` list the sounds the classifier listens for, not what
    it heard, so only ``classification`` identifies a cry.
    """
    if (event.classification or "").casefold() != CRY_CLASSIFICATION:
        return None
    return {ATTR_VOLUME_DECIBELS: event.volume_decibels}


@dataclass(frozen=True, kw_only=True)
class HarborEventEntityDescription[EventT: CameraEventUpdate](EventEntityDescription):
    """Describes a Harbor event entity."""

    event_type: str
    event_class: type[EventT]
    attributes_fn: Callable[[EventT], dict[str, Any] | None]
    """Return the event's attributes, or None to ignore the event."""


EVENTS: tuple[HarborEventEntityDescription[Any], ...] = (
    HarborEventEntityDescription[MotionDetectedUpdate](
        key="motion",
        translation_key="motion",
        device_class=EventDeviceClass.MOTION,
        event_types=["motion_detected"],
        event_type="motion_detected",
        event_class=MotionDetectedUpdate,
        attributes_fn=lambda event: {},
    ),
    HarborEventEntityDescription[NoiseDetectedUpdate](
        key="sound",
        translation_key="sound",
        event_types=["sound_detected"],
        event_type="sound_detected",
        event_class=NoiseDetectedUpdate,
        attributes_fn=lambda event: {ATTR_VOLUME_DECIBELS: event.volume_decibels},
    ),
    HarborEventEntityDescription[AudioClassificationUpdate](
        key="cry",
        translation_key="cry",
        event_types=["cry_detected"],
        event_type="cry_detected",
        event_class=AudioClassificationUpdate,
        attributes_fn=_cry_attributes,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HarborConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Harbor event entities from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        HarborEventEntity(coordinator, description) for description in EVENTS
    )


class HarborEventEntity(HarborEntity, EventEntity):
    """A Harbor detection, exposed as an event entity."""

    entity_description: HarborEventEntityDescription[Any]

    def __init__(
        self,
        coordinator: HarborCoordinator,
        description: HarborEventEntityDescription[Any],
    ) -> None:
        """Initialize the Harbor event entity."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @override
    async def async_added_to_hass(self) -> None:
        """Subscribe to the camera's detection events."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.coordinator.device.subscribe(
                self.entity_description.event_class, self._async_handle_event
            )
        )

    @callback
    def _async_handle_event(self, event: CameraEventUpdate) -> None:
        """Trigger the entity when the camera reports a detection."""
        attributes = self.entity_description.attributes_fn(event)
        if attributes is None:
            return
        self._trigger_event(self.entity_description.event_type, attributes)
        self.async_write_ha_state()
