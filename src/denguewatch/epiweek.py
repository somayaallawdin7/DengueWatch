from datetime import date, timedelta


def epi_week_start(year, week):
    jan4 = date(year, 1, 4)
    days_since_sunday = (jan4.weekday() + 1) % 7
    week1_start = jan4 - timedelta(days=days_since_sunday)
    return week1_start + timedelta(weeks=week - 1)


def weeks_in_year(year):
    return (epi_week_start(year + 1, 1) - epi_week_start(year, 1)).days // 7


def epi_week_of(day):
    for year in (day.year + 1, day.year, day.year - 1):
        start = epi_week_start(year, 1)
        if day >= start:
            return year, (day - start).days // 7 + 1
    raise ValueError(f"cannot place {day} in an epi week")
