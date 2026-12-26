from app.services.india_fares import IndiaFareIntelligenceService
from app.services.us_delays import USDelayIntelligenceService


def get_india_fare_service() -> IndiaFareIntelligenceService:
    return IndiaFareIntelligenceService()


def get_us_delay_service() -> USDelayIntelligenceService:
    return USDelayIntelligenceService()
