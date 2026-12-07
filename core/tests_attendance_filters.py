import datetime

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Attendance, Enrollment, Student, Unit


class AttendanceFilterTests(TestCase):
    def setUp(self):
        admin = User.objects.create_superuser('admin', 'a@example.com', 'pw12345!')
        self.client.force_login(admin)
        self.unit = Unit.objects.create(code='U1', name='Filter Unit', semester='1')
        self.ann = Student.objects.create(name='Ann Filter', class_level='L6', admission_number='AF1')
        self.bob = Student.objects.create(name='Bob Filter', class_level='L6', admission_number='BF1')
        today = timezone.localdate()
        self.today = today
        self.old = today - datetime.timedelta(days=10)
        self.new = today - datetime.timedelta(days=1)
        Attendance.objects.create(student=self.ann, unit=self.unit, date=self.old, status='Present')
        Attendance.objects.create(student=self.bob, unit=None, date=self.new, status='Absent')
        self.url = reverse('attendance')

    def test_unit_filter(self):
        response = self.client.get(self.url, {'unit': self.unit.id})
        self.assertContains(response, 'Ann Filter')
        self.assertNotContains(response, 'Bob Filter')

    def test_general_filter(self):
        response = self.client.get(self.url, {'unit': 'general'})
        self.assertContains(response, 'Bob Filter')
        self.assertNotContains(response, 'Ann Filter')

    def test_date_range(self):
        response = self.client.get(self.url, {'date_from': self.new.isoformat()})
        self.assertContains(response, 'Bob Filter')
        self.assertNotContains(response, 'Ann Filter')
        response = self.client.get(self.url, {'date_to': self.old.isoformat()})
        self.assertContains(response, 'Ann Filter')
        self.assertNotContains(response, 'Bob Filter')

    def test_status_filter(self):
        response = self.client.get(self.url, {'status': 'Absent'})
        self.assertContains(response, 'Bob Filter')
        self.assertNotContains(response, 'Ann Filter')

    def test_search(self):
        response = self.client.get(self.url, {'q': 'AF1'})
        self.assertContains(response, 'Ann Filter')
        self.assertNotContains(response, 'Bob Filter')

    def test_invalid_date_is_ignored(self):
        response = self.client.get(self.url, {'date_from': 'garbage'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Ann Filter')
        self.assertContains(response, 'Bob Filter')

    def test_profile_shows_unit_and_overall_rate(self):
        Enrollment.objects.create(student=self.ann, unit=self.unit)
        Attendance.objects.create(student=self.ann, unit=self.unit, date=self.new, status='Absent')
        Attendance.objects.create(student=self.ann, unit=None, date=self.today, status='Present')
        response = self.client.get(reverse('student_profile', args=[self.ann.pk]))
        self.assertContains(response, '50%')
        self.assertContains(response, '67%')
