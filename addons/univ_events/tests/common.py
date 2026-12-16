from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, new_test_user


class UnivEventsCommon(TransactionCase):
    """Общие данные: администратор, два организатора, три участника."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = new_test_user(
            cls.env, login='test_univ_admin', name='Тестовый администратор',
            groups='base.group_user,univ_events.group_univ_admin')
        cls.organizer = new_test_user(
            cls.env, login='test_univ_org1', name='Организатор 1',
            groups='base.group_user,univ_events.group_univ_organizer')
        cls.organizer2 = new_test_user(
            cls.env, login='test_univ_org2', name='Организатор 2',
            groups='base.group_user,univ_events.group_univ_organizer')
        cls.student1 = new_test_user(
            cls.env, login='test_univ_st1', name='Студент 1',
            groups='base.group_user,univ_events.group_univ_participant')
        cls.student2 = new_test_user(
            cls.env, login='test_univ_st2', name='Студент 2',
            groups='base.group_user,univ_events.group_univ_participant')
        cls.student3 = new_test_user(
            cls.env, login='test_univ_st3', name='Студент 3',
            groups='base.group_user,univ_events.group_univ_participant')
        cls.Event = cls.env['univ.event']
        cls.Registration = cls.env['univ.event.registration']

    def _new_event(self, user=None, limit=2, **kw):
        start = fields.Datetime.now() + timedelta(days=7)
        vals = {
            'name': 'Тестовое мероприятие',
            'event_type': 'lecture',
            'date_start': start,
            'date_end': start + timedelta(hours=2),
            'location': 'Ауд. 401-3',
            'seats_limit': limit,
        }
        vals.update(kw)
        return self.Event.with_user(user or self.organizer).create(vals)

    def _register(self, event, user):
        return self.Registration.with_user(user).create({'event_id': event.id})
