from datetime import date, timedelta


def epi_week_start(year, week):
    january_4 = date(year, 1, 4)
    days_since_sunday = (january_4.weekday() + 1) % 7
    week_1_start = january_4 - timedelta(days=days_since_sunday)
    return week_1_start + timedelta(weeks=week - 1)


def weeks_in_year(year):
    return (epi_week_start(year + 1, 1) - epi_week_start(year, 1)).days // 7


def epi_week_of(day):
    for year in (day.year + 1, day.year, day.year - 1):
        week_1_start = epi_week_start(year, 1)
        if day >= week_1_start:
            return year, (day - week_1_start).days // 7 + 1
    raise ValueError(f"cannot place {day} in an epi week")
