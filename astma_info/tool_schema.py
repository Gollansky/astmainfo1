def object_schema(**properties: dict) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


PEAK_FLOW_SCHEMAS = {
    "get_peak_flow_reading": object_schema(
        date={"type": "string", "pattern": r"^(?:[0-9]{4}-)?[0-9]{2}-[0-9]{2}$"},
        period={"enum": ["утро", "вечер"]},
    ) | {"required": ["date"]},
    "calculate_peak_flow_percent": object_schema(
        code={"type": "string", "pattern": r"^PEF-[0-9]{3}$"},
    ),
}

PEAK_FLOW_TITLES = {
    "get_peak_flow_reading": "Найти учебный замер пиковой скорости выдоха по дате и периоду",
    "calculate_peak_flow_percent": "Рассчитать процент от сохранённого личного лучшего значения по коду замера",
}
