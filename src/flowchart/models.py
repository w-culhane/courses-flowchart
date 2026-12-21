"""Domain data models for course flowcharts."""

from collections.abc import Mapping
from dataclasses import dataclass, field


class DataError(Exception):
    """Raised when course data has invalid or inconsistent requisites."""


@dataclass(frozen=True)
class Instructor:
    given: str
    family: str

    @property
    def short_name(self) -> str:
        return f"{self.given[0]}. {self.family}"


@dataclass(frozen=True)
class Course:
    code: str
    title: str
    credits: int
    instructors: tuple[Instructor, ...]
    prereqs: tuple[str, ...]
    coreqs: tuple[str, ...]
    exceptions: tuple[str, ...]
    term_index: int
    node_id: str

    @property
    def instructor_label(self) -> str:
        if not self.instructors:
            return "N/A"
        return "/".join(instructor.short_name for instructor in self.instructors)


@dataclass(frozen=True)
class Term:
    name: str
    courses: tuple[Course, ...]

    @property
    def total_credits(self) -> int:
        return sum(course.credits for course in self.courses)


@dataclass(frozen=True)
class Group:
    name: str
    subjects: tuple[str, ...]
    courses: tuple[str, ...]
    color: str
    dark_color: str | None = None  # None follows the built-in dark palette.


@dataclass(frozen=True)
class Chart:
    groups: tuple[Group, ...]
    terms: tuple[Term, ...]
    # How strongly links pull courses level, by (source, target) node IDs.
    weights: Mapping[tuple[str, str], int] = field(default_factory=dict)
    # Side of the target box where links end; others aim for its center.
    entries: Mapping[tuple[str, str], str] = field(default_factory=dict)

    def color_of(self, course: Course) -> str:
        return self.group_of(course).color if self.groups else "white"

    def group_of(self, course: Course) -> Group:
        """Find a course's group: by its code first, then by its subject."""
        for group in self.groups:
            if course.code in group.courses:
                return group
        subject = course.code.split()[0]
        for group in self.groups:
            if subject in group.subjects:
                return group
        raise DataError(f"{course.code}: course is in no group")


@dataclass(frozen=True)
class Edge:
    source_id: str
    target_id: str
    is_coreq: bool = False
