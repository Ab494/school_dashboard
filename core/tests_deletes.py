from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Student, Teacher, Unit


class SafeDeleteTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('admin', 'a@example.com', 'pw12345!')
        self.plain = User.objects.create_user('plain', password='pw12345!')
        self.student = Student.objects.create(name='Test Student', class_level='L6', admission_number='T1')
        self.teacher = Teacher.objects.create(first_name='Tess', last_name='Teacher', subject='ICT')
        self.unit = Unit.objects.create(code='U1', name='Test Unit', semester='1')

    def test_get_does_not_delete(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('delete_student', args=[self.student.pk]))
        self.assertEqual(response.status_code, 405)
        self.assertTrue(Student.objects.filter(pk=self.student.pk).exists())

    def test_post_deletes_with_permission(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('delete_student', args=[self.student.pk]))
        self.assertRedirects(response, reverse('students'), fetch_redirect_response=False)
        self.assertFalse(Student.objects.filter(pk=self.student.pk).exists())

    def test_user_without_permission_is_blocked(self):
        self.client.force_login(self.plain)
        for name, obj in [('delete_teacher', self.teacher), ('delete_unit', self.unit)]:
            response = self.client.post(reverse(name, args=[obj.pk]))
            self.assertEqual(response.status_code, 403)
        self.assertTrue(Teacher.objects.filter(pk=self.teacher.pk).exists())
        self.assertTrue(Unit.objects.filter(pk=self.unit.pk).exists())

    def test_anonymous_is_sent_to_login(self):
        response = self.client.post(reverse('delete_student', args=[self.student.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertIn('login', response['Location'])
        self.assertTrue(Student.objects.filter(pk=self.student.pk).exists())
