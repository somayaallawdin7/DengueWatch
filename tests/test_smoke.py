import denguewatch
from denguewatch import config


def test_package_imports():
    assert denguewatch.__version__


def test_project_root_has_pyproject():
    assert (config.PROJECT_ROOT / "pyproject.toml").exists()


def test_nine_distinct_districts():
    assert len(set(config.SELANGOR_DISTRICTS)) == 9
    assert sorted(config.DISTRICT_BY_PCODE.values()) == sorted(config.SELANGOR_DISTRICTS)
