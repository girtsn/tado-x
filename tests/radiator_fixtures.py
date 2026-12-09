"""Entirely synthetic radiator data for public regression tests."""

from copy import deepcopy

DEFINITION = {
    "schema_version": 1,
    "rating": "EN442 75/65/20 °C (Delta-T50)",
    "radiators": [
        {"physical_id": "sample-a", "floor": "sample", "room": "Example Alpha",
         "series": "Example", "radiator_type": "sample", "height_mm": 400,
         "length_mm": 600, "rated_output_w": 900},
        {"physical_id": "sample-b", "floor": "sample", "room": "Example Alpha",
         "series": "Example", "radiator_type": "sample", "height_mm": 500,
         "length_mm": 800, "rated_output_w": 1100},
        {"physical_id": "sample-c", "floor": "sample", "room": "Example Beta",
         "series": "Example", "radiator_type": "sample", "height_mm": 600,
         "length_mm": 900, "rated_output_w": 1500},
    ],
    "room_groups": {
        "sample_alpha": {"radiator_ids": ["sample-a", "sample-b"],
                         "aliases": ["Example Alpha", "Sample Alpha"]},
        "sample_beta": {"radiator_ids": ["sample-c"], "aliases": ["Example Beta"]},
    },
    "sources": ["https://example.test/synthetic-catalogue"],
}


def definition():
    return deepcopy(DEFINITION)


def zone(room_id, name, valves=1):
    return {"id": room_id, "name": name,
            "devices": [{"type": "VA04"} for _ in range(valves)]}


def zones():
    return [zone(1001, "Example Alpha", 2), zone(1002, "Example Beta")]


def legacy_source():
    fields = ("physical_id", "floor", "room", "series", "radiator_type",
              "height_mm", "length_mm", "rated_output_w")
    rows = ",\n".join(
        "Radiator(" + ", ".join(repr(row[key]) for key in fields) + ")"
        for row in DEFINITION["radiators"]
    )
    aliases = {key: tuple(value["aliases"])
               for key, value in DEFINITION["room_groups"].items()}
    groups = {key: tuple(value["radiator_ids"])
              for key, value in DEFINITION["room_groups"].items()}
    return (
        "# Synthetic legacy source; it is never executed by the preserver.\n"
        "RADIATORS = (\n" + rows + ",\n)\n"
        "ALIASES = " + repr(aliases) + "\n"
        "GROUP_PHYSICAL_IDS = " + repr(groups) + "\n"
        "RATING = " + repr(DEFINITION["rating"]) + "\n"
        "DESCO_SOURCE = " + repr(DEFINITION["sources"][0]) + "\n"
    )
