from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import UnivEventsCommon


@tagged('post_install', '-at_install', 'univ_events')
class TestUnivEventsSecurity(UnivEventsCommon):
    """Проверка безопасности через ORM под разными пользователями."""

    def test_s1_participant_visibility(self):
        """SEC-01: участник не видит черновики, но видит открытые."""
        draft = self._new_event(name='Черновик')
        opened = self._new_event(name='Открытое')
        opened.with_user(self.organizer).action_open()
        visible = self.Event.with_user(self.student1).search([])
        self.assertIn(opened, visible)
        self.assertNotIn(draft, visible)

    def test_s2_participant_cannot_create_or_open_event(self):
        """SEC-02: участник не может создать мероприятие и вызвать
        метод перехода напрямую через ORM (скрытая кнопка не защищает)."""
        with self.assertRaises(AccessError):
            self._new_event(user=self.student1)
        event = self._new_event()
        event.with_user(self.organizer).action_open()
        with self.assertRaises(AccessError):
            event.with_user(self.student1).action_close_registration()

    def test_s3_participant_registers_only_self(self):
        """SEC-03: участник не регистрирует другого и не видит чужие
        регистрации."""
        event = self._new_event()
        event.with_user(self.organizer).action_open()
        with self.assertRaises(AccessError):
            self.Registration.with_user(self.student1).create({
                'event_id': event.id,
                'participant_id': self.student2.id,
            })
        self._register(event, self.student1)
        self._register(event, self.student2)
        own = self.Registration.with_user(self.student1).search([])
        self.assertEqual(own.participant_id, self.student1)

    def test_s4_participant_cannot_mark_attendance(self):
        """SEC-04: участник не может отметить себе присутствие."""
        event = self._new_event()
        event.with_user(self.organizer).action_open()
        reg = self._register(event, self.student1)
        event.with_user(self.organizer).action_close_registration()
        with self.assertRaises(AccessError):
            reg.with_user(self.student1).action_attend()

    def test_s5_organizer_cannot_manage_foreign_event(self):
        """SEC-05: организатор не управляет чужим мероприятием
        и не видит его регистрации."""
        foreign = self._new_event(user=self.organizer2, name='Чужое')
        foreign.with_user(self.organizer2).action_open()
        reg = self._register(foreign, self.student1)
        with self.assertRaises(AccessError):
            foreign.with_user(self.organizer).action_cancel()
        with self.assertRaises(AccessError):
            foreign.with_user(self.organizer).write({'seats_limit': 100})
        regs = self.Registration.with_user(self.organizer).search([])
        self.assertNotIn(reg, regs)

    def test_s6_organizer_cannot_change_organizer(self):
        """SEC-06: организатор не может передать мероприятие другому."""
        event = self._new_event()
        with self.assertRaises(AccessError):
            event.with_user(self.organizer).write(
                {'organizer_id': self.organizer2.id})

    def test_s7_admin_sees_and_manages_all(self):
        """SEC-07: администратор видит все, включая чужие черновики,
        и может вернуть отмененное мероприятие в черновик."""
        draft = self._new_event(name='Черновик организатора 2',
                                user=self.organizer2)
        events = self.Event.with_user(self.admin).search([])
        self.assertIn(draft, events)
        draft.with_user(self.admin).action_cancel()
        draft.with_user(self.admin).action_draft()
        self.assertEqual(draft.state, 'draft')
        with self.assertRaises(AccessError):
            draft.with_user(self.organizer2).action_cancel()
            draft.with_user(self.organizer2).action_draft()
