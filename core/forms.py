from django import forms
from .models import Unit, Student, Teacher, Attendance
from django.contrib.auth.models import User, Group
from django.core.exceptions import ValidationError


class UnitForm(forms.ModelForm):
    class Meta:
        model = Unit
        fields = ['code', 'name', 'semester', 'teacher']

        widgets = {
            "code": forms.TextInput(attrs={"placeholder": "e.g. DRF201"}),
            "name": forms.TextInput(attrs={"placeholder": "e.g. Install Computer Software"}),
            "semester": forms.TextInput(attrs={"placeholder": "e.g. 1st Semester"}),
            "teacher": forms.Select()
            
        }

        def clean_code(self):
            code = self.clean_data["code"].strip().upper()
            if Unit.objects.filter(code=code).exists():
                raise forms.ValidationError("A unit with this code alreaddy exists. ")
            return code
                
            

# Update StudentForm to check for duplicates
class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = ["name", "class_level", "admission_number", "email", "date_added", "photo" ]
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'Enter student name'}),
            'class_level': forms.TextInput(attrs={'placeholder': 'Enter classs level'}),
            'admission_number': forms.TextInput(attrs={'placeholder': 'Enter admission number'}),
            'email': forms.EmailInput(attrs={'placeholder': 'Enter email'}),
            'date_added': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'photo': forms.ClearableFileInput(attrs={'class': 'form-control'}),
        }

    def clean_admission_number(self):
        admission_number = self.cleaned_data["admission_number"]
        if Student.objects.filter(admission_number__iexact=admission_number).exists():
            raise ValidationError("A student with this amission number already exists")
        return admission_number


# TeacherForm 
class TeacherForm(forms.ModelForm):
    class Meta:
        model = Teacher
        fields = ['first_name', 'last_name', 'email', 'subject']
        widgets = {
            'first_name': forms.TextInput(attrs={'placeholder': 'Enter first name'}),
            'last_name': forms.TextInput(attrs= {'placeholder': 'Enter last name'}),
            'email': forms.EmailInput(attrs={'placeholder': 'Enter email'}),
            'subject': forms.TextInput(attrs={'placeholder': 'Enter subject'}),
        }

# AttendanceForm
class AttendanceForm(forms.ModelForm):

    class Meta:
        model = Attendance
        fields = ['student', 'status']
        widgets = {
            'status': forms.Select(attrs={'class': 'form-select'}),
            'student': forms.Select(attrs={'class': 'form-select'}),
        }


from .models import Assessment


class AssessmentForm(forms.ModelForm):
    class Meta:
        model = Assessment
        fields = ['name', 'max_score', 'weight']
        labels = {'max_score': 'Maximum score', 'weight': 'Weight (% of final grade)'}
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. CAT 1'}),
            'max_score': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'weight': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
        }

    def __init__(self, *args, unit=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.unit = unit

    def clean(self):
        cleaned = super().clean()
        name = cleaned.get('name')
        max_score = cleaned.get('max_score')
        weight = cleaned.get('weight')
        if max_score is not None and max_score <= 0:
            self.add_error('max_score', "Maximum score must be above 0.")
        if weight is not None and not (0 < weight <= 100):
            self.add_error('weight', "Weight must be between 0 and 100.")
        if self.unit is not None:
            if name and self.unit.assessments.filter(name__iexact=name.strip()).exists():
                self.add_error('name', "This unit already has an assessment with that name.")
            if weight is not None and 0 < weight <= 100:
                used = sum((a.weight for a in self.unit.assessments.all()), 0)
                if used + weight > 100:
                    self.add_error('weight', f"Only {100 - used:g}% is left for this unit.")
        return cleaned



from .models import TimetableEntry


class TimetableEntryForm(forms.ModelForm):
    class Meta:
        model = TimetableEntry
        fields = ['unit', 'day', 'start_time', 'end_time', 'room']
        widgets = {
            'unit': forms.Select(attrs={'class': 'form-select'}),
            'day': forms.Select(attrs={'class': 'form-select'}),
            'start_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}, format='%H:%M'),
            'end_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}, format='%H:%M'),
            'room': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Lab 2 (optional)'}),
        }

    def clean(self):
        cleaned = super().clean()
        unit = cleaned.get('unit')
        day = cleaned.get('day')
        start = cleaned.get('start_time')
        end = cleaned.get('end_time')
        room = (cleaned.get('room') or '').strip()
        if start and end and end <= start:
            self.add_error('end_time', "End time must be after the start time.")
        elif unit and day is not None and start and end:
            overlapping = TimetableEntry.objects.filter(
                day=day, start_time__lt=end, end_time__gt=start
            ).select_related('unit')
            if self.instance.pk:
                overlapping = overlapping.exclude(pk=self.instance.pk)
            if room:
                clash = overlapping.filter(room__iexact=room).first()
                if clash:
                    self.add_error('room', f"{room} is already used by {clash.unit.code} at that time.")
            if unit.teacher_id:
                clash = overlapping.filter(unit__teacher_id=unit.teacher_id).first()
                if clash:
                    self.add_error('unit', f"This unit's teacher already teaches {clash.unit.code} at that time.")
        return cleaned
