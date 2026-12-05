from decimal import Decimal

from .models import Mark

# Change the boundaries here: (minimum percent, letter), highest first.
GRADE_BOUNDARIES = [(70, 'A'), (60, 'B'), (50, 'C'), (40, 'D'), (0, 'E')]


def letter_grade(percent):
    for minimum, letter in GRADE_BOUNDARIES:
        if percent >= minimum:
            return letter
    return 'E'


def unit_results(unit):
    """Return (assessments, rows, total_weight) for one unit's marks table."""
    assessments = list(unit.assessments.all())
    total_weight = sum((a.weight for a in assessments), Decimal('0'))
    enrollments = list(unit.enrollments.select_related('student').order_by('student__name'))
    marks = {
        (m.enrollment_id, m.assessment_id): m.score
        for m in Mark.objects.filter(enrollment__unit=unit)
    }

    rows = []
    for e in enrollments:
        cells = []
        total = Decimal('0')
        complete = bool(assessments)
        for a in assessments:
            score = marks.get((e.id, a.id))
            cells.append({'assessment': a, 'score': score})
            if score is None:
                complete = False
            elif a.max_score:
                total += score / a.max_score * a.weight
        percent = (total / total_weight * 100) if total_weight else None
        rows.append({
            'enrollment': e,
            'cells': cells,
            'total': total.quantize(Decimal('0.1')),
            'complete': complete,
            'grade': letter_grade(percent) if complete and percent is not None else None,
        })
    return assessments, rows, total_weight


def student_results(student):
    """One row per enrolled unit: marks, weighted total and grade for this student."""
    results = []
    enrollments = (student.enrollments
                   .select_related('unit__teacher')
                   .prefetch_related('unit__assessments', 'marks')
                   .order_by('unit__code'))
    for e in enrollments:
        assessments = list(e.unit.assessments.all())
        scores = {m.assessment_id: m.score for m in e.marks.all()}
        total_weight = sum((a.weight for a in assessments), Decimal('0'))
        total = Decimal('0')
        complete = bool(assessments)
        cells = []
        for a in assessments:
            score = scores.get(a.id)
            cells.append({'assessment': a, 'score': score})
            if score is None:
                complete = False
            elif a.max_score:
                total += score / a.max_score * a.weight
        percent = (total / total_weight * 100) if total_weight else None
        results.append({
            'unit': e.unit,
            'cells': cells,
            'total': total.quantize(Decimal('0.1')),
            'total_weight': total_weight,
            'has_marks': bool(scores),
            'grade': letter_grade(percent) if complete and percent is not None else None,
        })
    return results
