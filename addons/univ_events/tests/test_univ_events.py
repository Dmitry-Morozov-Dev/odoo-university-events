from datetime import timedelta

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import UnivEventsCommon


@tagged('post_install', '-at_install', 'univ_events')
class TestUnivEventsFlow(UnivEventsCommon):
    """Функциональные сценарии TC-01 - TC-10."""

    def test_01_create_event_draft(self):
        """TC-01: организатор создает мероприятие, оно в черновике."""
        event = self._new_event()
        self.assertEqual(event.state, 'draft')
        self.assertEqual(event.organizer_id, self.organizer)
        self.assertEqual(event.registered_count, 0)
        self.assertEqual(event.seats_available, 2)

    def test_02_end_before_start_rejected(self):
        """TC-02 (негативный): дата окончания раньше даты начала."""
        event = self._new_event()
        with self.assertRaises(ValidationError):
            event.with_user(self.organizer).write(
                {'date_end': event.date_start - timedelta(hours=1)})

    def test_03_register_and_computed_seats(self):
        """TC-03, TC-04: открытие регистрации и регистрация участника."""
        event = self._new_event()
        event.with_user(self.organizer).action_open()
        self.assertEqual(event.state, 'open')
        reg = self._register(event, self.student1)
        self.assertEqual(reg.state, 'confirmed')
        self.assertEqual(reg.participant_id, self.student1)
        self.assertEqual(event.registered_count, 1)
        self.assertEqual(event.seats_available, 1)
        self.assertEqual(event.fill_rate, 50.0)
        self.assertTrue(event.with_user(self.student1).is_registered)

    def test_04_duplicate_rejected(self):
        """TC-05 (негативный): повторная регистрация того же участника."""
        event = self._new_event()
        event.with_user(self.organizer).action_open()
        self._register(event, self.student1)
        with self.assertRaises(ValidationError):
            self._register(event, self.student1)

    def test_05_over_limit_rejected(self):
        """TC-06 (негативный): регистрация сверх лимита мест."""
        event = self._new_event(limit=2)
        event.with_user(self.organizer).action_open()
        self._register(event, self.student1)
        self._register(event, self.student2)
        self.assertEqual(event.seats_available, 0)
        with self.assertRaises(ValidationError):
            self._register(event, self.student3)

    def test_06_closed_or_cancelled_rejected(self):
        """TC-07 (негативный): регистрация на черновик, закрытое
        и отмененное мероприятие."""
        event = self._new_event()
        with self.assertRaises(ValidationError):
            self._register(event, self.student1)
        event.with_user(self.organizer).action_open()
        event.with_user(self.organizer).action_close_registration()
        with self.assertRaises(ValidationError):
            self._register(event, self.student1)
        event.with_user(self.organizer).action_cancel()
        with self.assertRaises(ValidationError):
            self._register(event, self.student1)

    def test_07_cancel_registration_frees_seat(self):
        """TC-08: участник отменяет регистрацию, место освобождается,
        после этого возможна повторная регистрация."""
        event = self._new_event(limit=1)
        event.with_user(self.organizer).action_open()
        reg = self._register(event, self.student1)
        self.assertEqual(event.seats_available, 0)
        reg.with_user(self.student1).action_cancel()
        self.assertEqual(reg.state, 'cancelled')
        self.assertEqual(event.seats_available, 1)
        reg2 = self._register(event, self.student2)
        self.assertEqual(reg2.state, 'confirmed')

    def test_08_full_lifecycle_and_attendance(self):
        """TC-09: open -> closed -> done, отметка присутствия."""
        event = self._new_event()
        event.with_user(self.organizer).action_open()
        reg = self._register(event, self.student1)
        with self.assertRaises(ValidationError):
            reg.with_user(self.organizer).action_attend()
        event.with_user(self.organizer).action_close_registration()
        reg.with_user(self.organizer).action_attend()
        self.assertEqual(reg.state, 'attended')
        event.with_user(self.organizer).action_done()
        self.assertEqual(event.state, 'done')
        self.assertEqual(event.registered_count, 1)

    def test_09_invalid_transition_rejected(self):
        """TC-10 (негативный): переход Черновик -> Проведено запрещен."""
        event = self._new_event()
        with self.assertRaises(ValidationError):
            event.with_user(self.organizer).action_done()
        self.assertEqual(event.state, 'draft')

    def test_10_cancel_event_cancels_registrations(self):
        """TC-11: отмена мероприятия отменяет активные регистрации."""
        event = self._new_event()
        event.with_user(self.organizer).action_open()
        reg = self._register(event, self.student1)
        event.with_user(self.organizer).action_cancel()
        self.assertEqual(event.state, 'cancel')
        self.assertEqual(reg.state, 'cancelled')
        self.assertEqual(event.registered_count, 0)

    def test_11_limit_below_registered_rejected(self):
        """TC-12 (негативный): лимит меньше числа зарегистрированных."""
        event = self._new_event(limit=2)
        event.with_user(self.organizer).action_open()
        self._register(event, self.student1)
        self._register(event, self.student2)
        with self.assertRaises(ValidationError):
            event.with_user(self.organizer).write({'seats_limit': 1})
