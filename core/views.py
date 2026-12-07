from django.shortcuts import render, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST
from .models import Student, Teacher, Attendance
from django.core.paginator import Paginator
from django.db.models import Q, Count
from django.utils import timezone
from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import permission_required, login_required, user_passes_test
from django.http import JsonResponse
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.models import User, Group
from .forms import UnitForm, StudentForm, TeacherForm
from .models import Unit
from django.db import IntegrityError
from django.utils import timezone
from .forms import AttendanceForm

# Dashboard 

@login_required
def dashboard(request):
    total_students = Student.objects.count()
    total_teachers = Teacher.objects.count()
    total_attendance = Attendance.objects.count()
    present_count = Attendance.objects.filter(status='present').count()
    absent_count = Attendance.objects.filter(status='absent').count()
    recent_students = Student.objects.order_by('-date_added')[:5]
    

    return render(request, 'dashboard.html', {
        'school_name': "Eldoret Poly ICT Group B",
        'total_students': total_students,
        'total_teachers': total_teachers,
        'total_attendance': total_attendance,
        'present_count': present_count,
        'absent_count': absent_count,
        'recent_students': recent_students,
    })

# Students list, logins required to view students details
@login_required
def students(request):
    query = request.GET.get('q', '')
    class_filter = request.GET.get('class_level', '')

    students = Student.objects.all().order_by('-date_added')

    # Search by name or admission number
    if query:
        students = students.filter(
            Q(name__icontains=query) | Q(admission_number__icontains=query)
        )

    # Filter by class level
    if class_filter:
        students = students.filter(class_level__icontains=class_filter)

    # Get all unique class levels for filter dropdown
    class_levels = Student.objects.values_list('class_level', flat=True).distinct()

    # Pagination - 10 students per page
    paginator = Paginator(students, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'students.html', {
        'students': page_obj,
        'page_obj': page_obj,
        'query': query,
        'class_filter': class_filter,
        'class_levels': class_levels,
        'total_count': students.count(),
    })

# Teachers views
def teachers(request):
    teachers = Teacher.objects.all()
    return render(request, 'teachers.html', {'teachers': teachers})

# Attendance views
@login_required
def attendance(request):
    import datetime as _dt
    params = request.GET
    records = Attendance.objects.select_related('student', 'unit').order_by('-date', '-id')

    unit_value = params.get('unit', '').strip()
    if unit_value == 'general':
        records = records.filter(unit__isnull=True)
    elif unit_value.isdigit():
        records = records.filter(unit_id=int(unit_value))

    status = params.get('status', '').strip()
    if status in ('Present', 'Absent'):
        records = records.filter(status=status)

    date_from = _parse_day(params.get('date_from'))
    date_to = _parse_day(params.get('date_to'))
    if date_from:
        records = records.filter(date__gte=date_from)
    if date_to:
        records = records.filter(date__lte=date_to)

    q = params.get('q', '').strip()
    if q:
        records = records.filter(Q(student__name__icontains=q) | Q(student__admission_number__icontains=q))

    page_obj = Paginator(records, 25).get_page(params.get('page'))
    query = params.copy()
    query.pop('page', None)
    query.pop('open', None)
    return render(request, 'attendance.html', {
        'attendance_records': page_obj,
        'page_obj': page_obj,
        'units': Unit.objects.order_by('code'),
        'filters': {
            'q': q,
            'unit': unit_value,
            'status': status,
            'date_from': date_from.isoformat() if date_from else '',
            'date_to': date_to.isoformat() if date_to else '',
        },
        'qs': query.urlencode(),
        'total': page_obj.paginator.count,
        'today': _dt.date.today(),
    })


@login_required
@permission_required('core.add_student', raise_exception=True)
def add_student(request):
    if request.method == 'POST':
        form = StudentForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, "Student added successfully.")
                if is_modal(request):
                    return JsonResponse({'ok': True})
                return redirect('students')
            except IntegrityError:
                form.add_error('admission_number', "A student with this admission number already exists.")
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = StudentForm()

    template = 'partials/student_form.html' if is_modal(request) else 'add_student.html'
    return render(request, template, {'form': form})


@login_required
@permission_required('core.add_teacher')
def add_teacher(request):
    if request.method == 'POST':
        form = TeacherForm(request.POST)
        if form.is_valid():
            form.save()
            if is_modal(request):
                return JsonResponse({'ok': True})
            return redirect('teachers')
    else:
        form = TeacherForm()
    template = 'partials/teacher_form.html' if is_modal(request) else 'add_teacher.html'
    return render(request, template, {'form': form})



@login_required
@permission_required('core.add_attendance', raise_exception=True)
def add_attendance(request):
    import datetime as _dt
    import logging
    from django.db import transaction
    from .models import Enrollment

    source = request.POST if request.method == 'POST' else request.GET
    today = timezone.localdate()

    unit_raw = (source.get('unit') or '').strip()
    unit = Unit.objects.filter(pk=int(unit_raw)).first() if unit_raw.isdigit() else None

    error = None
    raw_date = (source.get('date') or '').strip()
    try:
        day = _dt.date.fromisoformat(raw_date) if raw_date else today
    except ValueError:
        day = today
        error = "Enter a valid date."

    if unit is not None:
        enrolled = Enrollment.objects.filter(unit=unit).select_related('student').order_by('student__name')
        students = [e.student for e in enrolled]
    else:
        students = list(Student.objects.order_by('name'))

    existing_qs = Attendance.objects.filter(date=day, student__in=students)
    if unit is not None:
        existing_qs = existing_qs.filter(unit=unit)
    else:
        existing_qs = existing_qs.filter(unit__isnull=True)
    existing = {rec.student_id: rec for rec in existing_qs.order_by('id')}

    if request.method == 'POST' and error is None:
        if day > today:
            error = "You can't mark attendance for a future date."
        elif unit_raw and unit is None:
            error = "That unit no longer exists."
        elif not students:
            error = "There are no students to mark."
        else:
            saved = 0
            newly_absent = []
            with transaction.atomic():
                for student in students:
                    status = request.POST.get(f'status_{student.id}')
                    if status not in ('Present', 'Absent'):
                        continue
                    record = existing.get(student.id)
                    if record is None:
                        Attendance.objects.create(student=student, unit=unit, date=day, status=status)
                        changed = True
                    elif record.status != status:
                        record.status = status
                        record.save(update_fields=['status'])
                        changed = True
                    else:
                        changed = False
                    saved += 1
                    if changed and status == 'Absent':
                        newly_absent.append(student)

            label = unit.code if unit is not None else 'General'
            messages.success(
                request,
                f"Attendance saved for {saved} student{'s' if saved != 1 else ''} ({label}, {day:%b %d, %Y}).",
            )

            sent = failed = 0
            if newly_absent:
                from core.emails.notifications import send_absence_notification
                log = logging.getLogger(__name__)
                for student in newly_absent:
                    if not student.email:
                        continue
                    try:
                        send_absence_notification(student, day)
                        sent += 1
                    except Exception:
                        failed += 1
                        log.exception("Absence notification failed for student %s", student.pk)
            if sent:
                messages.info(request, f"Absence notification sent to {sent} student{'s' if sent != 1 else ''}.")
            if failed:
                messages.warning(request, f"{failed} absence notification{'s' if failed != 1 else ''} could not be sent.")

            if is_modal(request):
                return JsonResponse({'ok': True})
            return redirect('attendance')

    if not is_modal(request):
        if error:
            messages.error(request, error)
        return redirect(reverse('attendance') + '?open=add_attendance')

    rows = []
    for student in students:
        posted = request.POST.get(f'status_{student.id}') if request.method == 'POST' else None
        marked = existing.get(student.id)
        rows.append({
            'student': student,
            'status': posted or (marked.status if marked else 'Present'),
            'marked': marked is not None,
        })
    return render(request, 'partials/attendance_form.html', {
        'units': Unit.objects.order_by('code'),
        'unit': unit,
        'day': day,
        'today': today,
        'rows': rows,
        'already': sum(1 for r in rows if r['marked']),
        'error': error,
    })
# Views for student list
def student_list(request):
    query = request.GET.get('q')
    students = Student.objects.all()
    if query:
        students = students.filter(Q(name_icontains=query) | Q(class_level_icontains=query))
        paginator = Paginator(students, 10)
        page_number = request.GET.get('page')
        page_obj = paginator.get_page(page_number)
        return render(request, 'students.html', {'page_obj': page_obj})
    

def teachers_list(request):
    query = request.GET.get('q')
    students = Student.objects.all()
    if query:
        teachers = teachers.filter(Q(name_icontains=query) | Q(subject_icontains=query))
        paginator = Paginator(teachers, 10)
        page_number = request.GET.get('page')
        page_obj = paginator.get_page(page_number)
        return render(request, 'teachers.html', {'page_obj': page_obj})


def attendance_list(request):
    
    attendance = Attendance.objects.all()
    
    return render(request, 'attendance.html', {'attendance': attendance})

 
@login_required
@permission_required('core.delete_student', raise_exception=True)
@require_POST
def delete_student(request, pk):
    student = get_object_or_404(Student, pk=pk)
    name = student.name
    student.delete()
    messages.success(request, f"Deleted student {name}.")
    return redirect('students')

# Views to delete teachers
@login_required
@permission_required('core.delete_teacher', raise_exception=True)
@require_POST
def delete_teacher(request, pk):
    teacher = get_object_or_404(Teacher, pk=pk)
    name = teacher.full_name()
    teacher.delete()
    messages.success(request, f"Deleted teacher {name}.")
    return redirect('teachers')


@login_required
@permission_required('core.delete_attendance', raise_exception=True)
@require_POST
def delete_attendance(request, pk):
    record = get_object_or_404(Attendance, pk=pk)
    label = str(record)
    record.delete()
    messages.success(request, f"Deleted attendance record: {label}.")
    return redirect('attendance')

def get_counts(request):
    data = {
        'total_students': Student.objects.count(),
        'total_teachers': Teacher.objects.count(),
    }
    return JsonResponse(data)


def login_view(request):
    error = None

    if request.method == 'POST':
        username = request.POST['username']
        password = request.POST['password']
        remember = request.POST.get('remember_me')

        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)

            if not remember:
                request.session.set_expiry(0)  # Expires on browser close
            else:
                request.session.set_expiry(1209600)  # 2 weeks

            return redirect('dashboard')
        else:
            error = 'Invalid username or password'

    return render(request, 'login.html', {'error': error})

def logout_view(request):
    logout(request)
    return redirect('login')

def register_view(request):
    if request.method == 'POST':
        username = request.POST['username']
        email = request.POST['email']
        password1 = request.POST['password1']
        password2 = request.POST['password2']

        if password1 == password2:
            return render(request, 'register.html', {'error': 'Passwords do not match.'})
        if User.objects.filter(username=username).exists():
            return render(request, 'register.html', {'error': 'Username already exists.'})
        user = User.objects.create_user(username=username, email=email, password=password1)
        user.save()
        login(request, user)
        return redirect('dashboard') # redirect to dashboard after successful registration
    return render(request, 'register.html') 

def about_view(request):
    return render(request, 'about.html')

def contact_view(request):
    return render(request, 'contact.html')

# define unit here
from .models import Unit

def units_list(request):
    units = Unit.objects.all()
    return render(request, 'units_list.html', {'units': units})

def teacher_units(request):
    units = Unit.objects.filter(teacher=request.user)
    return render(request, 'teacher_list.html', {'units': units}) 




def unit_list(request):
    units =Unit.objects.all()
    return render(request, 'units/unit_list.html', {'units': units})

# views to add units

@login_required
@permission_required("core.add_unit", raise_exception=True)
def unit_add(request):
    if request.method == 'POST':
        form = UnitForm(request.POST or None)
        if form.is_valid():
           form.save()
           messages.success(request, "Unit added successfully.")
           if is_modal(request):
               return JsonResponse({'ok': True})
           return redirect('unit_list')
    else:
        form = UnitForm()
    template = 'partials/unit_form.html' if is_modal(request) else 'add_unit.html'
    return render(request, template, {'form': form})

@login_required
@permission_required("core.change_unit", raise_exception=True)
def unit_edit(request, unit_id):
    unit = get_object_or_404(Unit, id=unit_id)
    form = UnitForm(request.POST or None, instance=unit)
    if form.is_valid():
        form.save()
        if is_modal(request):
            return JsonResponse({'ok': True})
        return redirect('unit_list')
    template = 'partials/unit_form.html' if is_modal(request) else 'unit_form.html'
    return render(request, template, {'form': form})

@login_required
@permission_required('core.delete_unit', raise_exception=True)
@require_POST
def unit_delete(request, unit_id):
    unit = get_object_or_404(Unit, id=unit_id)
    code = unit.code
    unit.delete()
    messages.success(request, f"Deleted unit {code}.")
    return redirect('unit_list')

# Attendance summary to summaries the attendance of each student

def attendance_summary(request):
    students = Student.objects.all()
    report_data = []

    total_present = 0
    total_absent = 0

    for student in students:
        total = Attendance.objects.filter(student=student).count()
        present = Attendance.objects.filter(student=student, status='Present').count()
        absent = Attendance.objects.filter(student=student, status='Absent').count()
        total_present += present
        total_absent += absent
        
        percentage= 0
        if total > 0:
            percentage = round((present / total) * 100, 2) 
        report_data.append({
                'student': student.name,
                'present': present,
                'absent': absent,
                'percentage': percentage,

            })
        

    return render(request, 'attendance_summary.html', {
        'report_data': report_data,
        'total_present': total_present,
        'total_absent': total_absent,

    })

# class mission and vision
def static_mission_vision(request):
    return render(request, 'mission_vision.html')



        


    













# ── Health Check ──────────────────────────────────────
# Used by Render and UptimeRobot to verify the app is running
import time
from django.http import JsonResponse
from django.conf import settings
from django.db import connection

def health_check(request):
    start = time.time()

    # Check database
    db_status = 'healthy'
    db_response_time = None
    try:
        db_start = time.time()
        connection.ensure_connection()
        db_response_time = round((time.time() - db_start) * 1000, 2)
    except Exception:
        db_status = 'unhealthy'

    response_time = round((time.time() - start) * 1000, 2)

    data = {
        'status': 'healthy' if db_status == 'healthy' else 'degraded',
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'environment': settings.DEBUG and 'development' or 'production',
        'services': {
            'database': {
                'status': db_status,
                'response_time_ms': db_response_time,
            }
        },
        'response_time_ms': response_time,
    }

    status_code = 200 if db_status == 'healthy' else 503
    return JsonResponse(data, status=status_code)


# ── Export Attendance PDF ─────────────────────────────
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.units import inch
from django.http import HttpResponse
import datetime


def export_attendance_pdf(request):
    # Get data — same as attendance_summary view
    students = Student.objects.all()
    report_data = []
    total_present = 0
    total_absent = 0

    for student in students:
        total = Attendance.objects.filter(student=student).count()
        present = Attendance.objects.filter(student=student, status='Present').count()
        absent = Attendance.objects.filter(student=student, status='Absent').count()
        total_present += present
        total_absent += absent
        percentage = round((present / total) * 100, 2) if total > 0 else 0
        report_data.append({
            'student': student.name,
            'present': present,
            'absent': absent,
            'percentage': percentage,
        })

    # Create PDF response
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="attendance_report.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    # ── Title ─────────────────────────────────────────
    title = Paragraph("<b>Eldoret National Poly ICT Group B</b>", styles['Title'])
    subtitle = Paragraph("Attendance Summary Report", styles['Heading2'])
    date_str = Paragraph(
        f"Generated on: {datetime.datetime.now().strftime('%B %d, %Y at %H:%M')}",
        styles['Normal']
    )
    elements.extend([title, subtitle, date_str, Spacer(1, 0.3 * inch)])

    # ── Summary Stats ─────────────────────────────────
    stats_data = [
        ['Total Students', 'Total Present', 'Total Absent'],
        [str(len(report_data)), str(total_present), str(total_absent)],
    ]
    stats_table = Table(stats_data, colWidths=[2 * inch, 2 * inch, 2 * inch])
    stats_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a237e')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTSIZE', (0, 1), (-1, 1), 14),
        ('FONTNAME', (0, 1), (-1, 1), 'Helvetica-Bold'),
        ('TEXTCOLOR', (0, 1), (0, 1), colors.HexColor('#1a237e')),
        ('TEXTCOLOR', (1, 1), (1, 1), colors.HexColor('#2e7d32')),
        ('TEXTCOLOR', (2, 1), (2, 1), colors.HexColor('#c62828')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white]),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    elements.extend([stats_table, Spacer(1, 0.3 * inch)])

    # ── Main Table ────────────────────────────────────
    table_data = [['#', 'Student Name', 'Days Present', 'Days Absent', 'Attendance %', 'Status']]

    for i, item in enumerate(report_data, 1):
        if item['percentage'] >= 75:
            status = 'Good'
        elif item['percentage'] >= 50:
            status = 'Average'
        elif item['percentage'] > 0:
            status = 'Poor'
        else:
            status = 'No Records'

        table_data.append([
            str(i),
            item['student'],
            str(item['present']),
            str(item['absent']),
            f"{item['percentage']}%",
            status,
        ])

    main_table = Table(table_data, colWidths=[0.4*inch, 2.2*inch, 1.1*inch, 1.1*inch, 1.1*inch, 1.1*inch])
    main_table.setStyle(TableStyle([
        # Header
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a237e')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        # Rows
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f5f7ff')]),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))

    # Color code the Status column
    for i, item in enumerate(report_data, 1):
        if item['percentage'] >= 75:
            main_table.setStyle(TableStyle([
                ('TEXTCOLOR', (5, i), (5, i), colors.HexColor('#2e7d32')),
                ('FONTNAME', (5, i), (5, i), 'Helvetica-Bold'),
            ]))
        elif item['percentage'] >= 50:
            main_table.setStyle(TableStyle([
                ('TEXTCOLOR', (5, i), (5, i), colors.HexColor('#f57f17')),
            ]))
        elif item['percentage'] > 0:
            main_table.setStyle(TableStyle([
                ('TEXTCOLOR', (5, i), (5, i), colors.HexColor('#c62828')),
            ]))

    elements.append(main_table)

    # ── Footer ────────────────────────────────────────
    elements.append(Spacer(1, 0.3 * inch))
    footer = Paragraph(
        "This report was generated automatically by the School Management System.",
        styles['Italic']
    )
    elements.append(footer)

    doc.build(elements)
    return response


def is_modal(request):
    return request.headers.get("x-requested-with") == "XMLHttpRequest"


# ---- Unit enrollment ----
from .models import Enrollment


@login_required
def unit_detail(request, unit_id):
    unit = get_object_or_404(Unit.objects.select_related('teacher'), id=unit_id)
    enrollments = unit.enrollments.select_related('student').order_by('student__name')
    return render(request, 'unit_detail.html', {'unit': unit, 'enrollments': enrollments})


@login_required
@permission_required("core.add_unit", raise_exception=True)
def unit_enroll(request, unit_id):
    unit = get_object_or_404(Unit, id=unit_id)
    if request.method == 'POST':
        ids = {int(i) for i in request.POST.getlist('students') if i.isdigit()}
        valid = set(Student.objects.filter(id__in=ids).values_list('id', flat=True))
        current = set(unit.enrollments.values_list('student_id', flat=True))
        Enrollment.objects.bulk_create(
            [Enrollment(student_id=sid, unit=unit) for sid in valid - current],
            ignore_conflicts=True,
        )
        removing = unit.enrollments.filter(student_id__in=current - valid)
        from .models import Mark as _Mark
        blocked_ids = set(_Mark.objects.filter(enrollment__in=removing).values_list('enrollment_id', flat=True))
        removing.exclude(id__in=blocked_ids).delete()
        if blocked_ids:
            names = ", ".join(unit.enrollments.filter(id__in=blocked_ids).values_list('student__name', flat=True))
            messages.warning(request, f"Not un-enrolled (they have marks): {names}. Clear their marks first.")
        messages.success(request, f"Enrollment updated for {unit.code}.")
        if is_modal(request):
            return JsonResponse({'ok': True})
        return redirect('unit_detail', unit_id=unit.id)
    if not is_modal(request):
        return redirect('unit_detail', unit_id=unit.id)
    return render(request, 'partials/enroll_form.html', {
        'unit': unit,
        'students': Student.objects.order_by('name'),
        'enrolled_ids': set(unit.enrollments.values_list('student_id', flat=True)),
    })


# ---- Marks and grades ----
from decimal import Decimal, InvalidOperation
from django.core.exceptions import PermissionDenied
from django.db import transaction
from .models import Assessment, Mark
from .forms import AssessmentForm
from .grading import unit_results, GRADE_BOUNDARIES


@login_required
@permission_required("core.add_unit", raise_exception=True)
def assessment_add(request, unit_id):
    unit = get_object_or_404(Unit, id=unit_id)
    form = AssessmentForm(request.POST or None, unit=unit)
    if request.method == 'POST' and form.is_valid():
        assessment = form.save(commit=False)
        assessment.unit = unit
        assessment.save()
        messages.success(request, f"{assessment.name} added to {unit.code}.")
        if is_modal(request):
            return JsonResponse({'ok': True})
        return redirect('unit_marks', unit_id=unit.id)
    if not is_modal(request):
        return redirect('unit_marks', unit_id=unit.id)
    return render(request, 'partials/assessment_form.html', {'form': form, 'unit': unit})


@login_required
@permission_required("core.add_unit", raise_exception=True)
def assessment_defaults(request, unit_id):
    unit = get_object_or_404(Unit, id=unit_id)
    if request.method == 'POST' and not unit.assessments.exists():
        for name, max_score, weight in [('CAT 1', 30, 15), ('CAT 2', 30, 15), ('Exam', 70, 70)]:
            Assessment.objects.create(unit=unit, name=name, max_score=max_score, weight=weight)
        messages.success(request, "Default assessments created.")
    return redirect('unit_marks', unit_id=unit.id)


@login_required
def unit_marks(request, unit_id):
    unit = get_object_or_404(Unit.objects.select_related('teacher'), id=unit_id)
    can_edit = request.user.has_perm('core.add_unit')

    if request.method == 'POST':
        if not can_edit:
            raise PermissionDenied
        assessments = list(unit.assessments.all())
        enrollments = list(unit.enrollments.select_related('student'))
        existing = {
            (m.enrollment_id, m.assessment_id): m
            for m in Mark.objects.filter(enrollment__unit=unit)
        }
        saved, errors = 0, []
        with transaction.atomic():
            for e in enrollments:
                for a in assessments:
                    key = (e.id, a.id)
                    raw = request.POST.get(f'score_{e.id}_{a.id}', '').strip()
                    if raw == '':
                        if key in existing:
                            existing[key].delete()
                        continue
                    try:
                        score = Decimal(raw)
                    except InvalidOperation:
                        errors.append(f"{e.student.name}: '{raw}' is not a number ({a.name}).")
                        continue
                    if not score.is_finite() or score < 0 or score > a.max_score:
                        errors.append(f"{e.student.name}: {a.name} must be between 0 and {format(a.max_score.normalize(), 'f')}.")
                        continue
                    Mark.objects.update_or_create(
                        enrollment=e, assessment=a, defaults={'score': score},
                    )
                    saved += 1
        for msg in errors[:5]:
            messages.error(request, msg)
        if len(errors) > 5:
            messages.error(request, f"...and {len(errors) - 5} more invalid scores were skipped.")
        messages.success(request, f"Saved {saved} mark{'s' if saved != 1 else ''}.")
        return redirect('unit_marks', unit_id=unit.id)

    assessments, rows, total_weight = unit_results(unit)
    return render(request, 'unit_marks.html', {
        'unit': unit,
        'assessments': assessments,
        'rows': rows,
        'total_weight': total_weight,
        'can_edit': can_edit,
        'grade_key': GRADE_BOUNDARIES,
    })



# ---- Student profile ----
from .grading import student_results


@login_required
def student_profile(request, pk):
    student = get_object_or_404(Student, pk=pk)
    records = Attendance.objects.filter(student=student).order_by('-date', '-id')
    present = records.filter(status='Present').count()
    absent = records.filter(status='Absent').count()
    total = present + absent
    per_unit = {}
    unit_rows = records.filter(unit__isnull=False).order_by().values('unit_id', 'status').annotate(n=Count('id'))
    for row in unit_rows:
        per_unit.setdefault(row['unit_id'], {'Present': 0, 'Absent': 0})[row['status']] = row['n']
    results = student_results(student)
    for r in results:
        counts = per_unit.get(r['unit'].id, {'Present': 0, 'Absent': 0})
        n = counts['Present'] + counts['Absent']
        r['att_present'] = counts['Present']
        r['att_total'] = n
        r['att_rate'] = round(counts['Present'] / n * 100) if n else None
    return render(request, 'student_profile.html', {
        'student': student,
        'present': present,
        'absent': absent,
        'rate': round(present / total * 100) if total else None,
        'recent': records[:15],
        'results': results,
    })



# ---- Student transcript (PDF) ----
@login_required
def student_transcript_pdf(request, pk):
    import datetime as _dt
    from xml.sax.saxutils import escape
    from django.http import HttpResponse
    from django.utils.text import slugify
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from .grading import student_results, GRADE_BOUNDARIES

    def fmt(d):
        return format(d.normalize(), 'f')

    student = get_object_or_404(Student, pk=pk)
    results = student_results(student)
    records = Attendance.objects.filter(student=student)
    present = records.filter(status='Present').count()
    absent = records.filter(status='Absent').count()
    days = present + absent
    rate = f"{round(present / days * 100)}%" if days else "n/a"

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = (
        f'attachment; filename="transcript_{slugify(student.admission_number) or student.pk}.pdf"'
    )

    styles = getSampleStyleSheet()
    small = ParagraphStyle('small', parent=styles['Normal'], fontSize=8, leading=10)
    doc = SimpleDocTemplate(response, pagesize=A4, title=f"Transcript - {student.name}")
    els = [
        Paragraph("<b>Eldoret National Poly ICT Group B</b>", styles['Title']),
        Paragraph("Student Academic Transcript", styles['Heading2']),
        Paragraph(f"Generated on: {_dt.datetime.now().strftime('%B %d, %Y at %H:%M')}", styles['Normal']),
        Spacer(1, 0.25 * inch),
    ]

    info = Table([
        ['Name', student.name, 'Admission No.', student.admission_number],
        ['Class', student.class_level, 'Attendance', f"{rate} ({present} present, {absent} absent)"],
    ], colWidths=[0.9 * inch, 2.1 * inch, 1.1 * inch, 2.15 * inch])
    info.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    els.extend([info, Spacer(1, 0.3 * inch)])

    if results:
        rows = [['Unit', 'Name', 'Marks', 'Total', 'Grade']]
        for r in results:
            parts = []
            for c in r['cells']:
                got = fmt(c['score']) if c['score'] is not None else "-"
                parts.append(f"{escape(c['assessment'].name)}: {got}/{fmt(c['assessment'].max_score)}")
            rows.append([
                r['unit'].code,
                Paragraph(escape(r['unit'].name), small),
                Paragraph(", ".join(parts) or "No assessments", small),
                f"{fmt(r['total'])} / {fmt(r['total_weight'])}" if r['has_marks'] else "-",
                r['grade'] or "Incomplete",
            ])
        table = Table(rows, colWidths=[0.8 * inch, 1.8 * inch, 2.2 * inch, 0.8 * inch, 0.65 * inch], repeatRows=1)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a237e')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ALIGN', (3, 0), (-1, -1), 'CENTER'),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f4f6fb')]),
        ]))
        els.append(table)
    else:
        els.append(Paragraph("This student is not enrolled in any unit yet.", styles['Normal']))

    key = "  |  ".join(f"{letter}: {minimum}%+" for minimum, letter in GRADE_BOUNDARIES)
    els.extend([Spacer(1, 0.25 * inch), Paragraph(f"Grading key: {key}", small)])
    doc.build(els)
    return response



# ---- Timetable ----
from django.views.decorators.http import require_POST
from .models import TimetableEntry
from .forms import TimetableEntryForm


@login_required
def timetable(request):
    entries = list(TimetableEntry.objects.select_related('unit__teacher'))
    today = timezone.now().date().weekday()
    days = [
        {
            'value': value,
            'label': label,
            'is_today': value == today,
            'entries': [e for e in entries if e.day == value],
        }
        for value, label in TimetableEntry.DAY_CHOICES
    ]
    return render(request, 'timetable.html', {
        'days': days,
        'can_edit': request.user.has_perm('core.add_unit'),
    })


@login_required
@permission_required("core.add_unit", raise_exception=True)
def timetable_add(request):
    form = TimetableEntryForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        entry = form.save()
        messages.success(request, f"Class added: {entry}.")
        if is_modal(request):
            return JsonResponse({'ok': True})
        return redirect('timetable')
    if not is_modal(request):
        return redirect('timetable')
    return render(request, 'partials/timetable_form.html', {'form': form})


@login_required
@permission_required("core.add_unit", raise_exception=True)
@require_POST
def timetable_delete(request, pk):
    entry = get_object_or_404(TimetableEntry, pk=pk)
    label = str(entry)
    entry.delete()
    messages.success(request, f"Removed: {label}.")
    return redirect('timetable')


def _parse_day(raw):
    import datetime as _dt
    try:
        return _dt.date.fromisoformat(raw.strip()) if raw else None
    except ValueError:
        return None
