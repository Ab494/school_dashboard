import datetime

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Attendance, Enrollment, Student, Unit


class UnitAttendanceTests(TestCase):
    def setUp(self):
        admin = User.objects.create_superuser('admin', 'a@example.com', 'pw12345!')
        self.client.force_login(admin)
        self.unit = Unit.objects.create(code='U1', name='Test Unit', semester='1')
        self.ann = Student.objects.create(name='Ann Enrolled', class_level='L6', admission_number='A1')
        self.bob = Student.objects.create(name='Bob Enrolled', class_level='L6', admission_number='B1')
        self.out = Student.objects.create(name='Zed Outsider', class_level='L6', admission_number='C1')
        Enrollment.objects.create(student=self.ann, unit=self.unit)
        Enrollment.objects.create(student=self.bob, unit=self.unit)
        self.url = reverse('add_attendance')
        self.day = timezone.localdate() - datetime.timedelta(days=2)

    def post(self, **extra):
        data = {
            'unit': self.unit.id,
            'date': self.day.isoformat(),
            f'status_{self.ann.id}': 'Present',
            f'status_{self.bob.id}': 'Absent',
            f'status_{self.out.id}': 'Present',
        }
        data.update(extra)
        return self.client.post(self.url, data, HTTP_X_REQUESTED_WITH='XMLHttpRequest')

    def test_saves_enrolled_students_with_chosen_date(self):
        response = self.post()
        self.assertEqual(response.json(), {'ok': True})
        self.assertEqual(Attendance.objects.count(), 2)
        self.assertEqual(Attendance.objects.get(student=self.ann).status, 'Present')
        self.assertEqual(Attendance.objects.get(student=self.bob).status, 'Absent')
        self.assertEqual(Attendance.objects.get(student=self.ann).date, self.day)
        self.assertEqual(Attendance.objects.get(student=self.ann).unit, self.unit)
        self.assertFalse(Attendance.objects.filter(student=self.out).exists())

    def test_marking_again_updates_instead_of_duplicating(self):
        self.post()
        self.post(**{f'status_{self.bob.id}': 'Present'})
        self.assertEqual(Attendance.objects.count(), 2)
        self.assertEqual(Attendance.objects.get(student=self.bob).status, 'Present')

    def test_future_date_is_rejected(self):
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        response = self.post(date=tomorrow.isoformat())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'future date')
        self.assertEqual(Attendance.objects.count(), 0)

    def test_form_lists_only_enrolled_students_for_a_unit(self):
        response = self.client.get(self.url, {'unit': self.unit.id}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertContains(response, 'Ann Enrolled')
        self.assertContains(response, 'Bob Enrolled')
        self.assertNotContains(response, 'Zed Outsider')

    def test_direct_visit_redirects_to_list_with_modal_open(self):
        response = self.client.get(self.url)
        self.assertRedirects(
            response, reverse('attendance') + '?open=add_attendance', fetch_redirect_response=False
        )
