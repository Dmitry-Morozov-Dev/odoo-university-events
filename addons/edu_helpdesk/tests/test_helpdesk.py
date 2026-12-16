from datetime import timedelta

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestHelpdesk(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.category = cls.env.ref('edu_helpdesk.category_software')
        cls.requester = cls.env['res.users'].create({
            'name': 'Test Requester',
            'login': 'test_requester_helpdesk',
            'group_ids': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('edu_helpdesk.group_helpdesk_user').id,
            ])],
        })
        cls.specialist = cls.env['res.users'].create({
            'name': 'Test Specialist',
            'login': 'test_specialist_helpdesk',
            'group_ids': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('edu_helpdesk.group_helpdesk_specialist').id,
            ])],
        })
        cls.manager = cls.env['res.users'].create({
            'name': 'Test Manager',
            'login': 'test_manager_helpdesk',
            'group_ids': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('edu_helpdesk.group_helpdesk_manager').id,
            ])],
        })
        cls.ticket = cls.env['edu.helpdesk.ticket'].with_user(
            cls.requester).create({
                'name': 'Test Ticket',
                'description': 'Test description',
                'category_id': cls.category.id,
                'priority': 'critical',
            })

    def test_initial_state(self):
        self.assertEqual(self.ticket.state, 'new')

    def test_sla_deadline(self):
        expected = self.ticket.create_date + timedelta(hours=4)
        self.assertEqual(self.ticket.sla_deadline, expected)

    def test_requester_cannot_close(self):
        with self.assertRaises(AccessError):
            self.ticket.with_user(self.requester).action_close()

    def test_requester_cannot_assign(self):
        with self.assertRaises(AccessError):
            self.ticket.with_user(self.requester).write(
                {'assignee_id': self.requester.id})

    def test_full_cycle_and_invalid_transition(self):
        ticket = self.ticket.with_user(self.manager)
        with self.assertRaises(ValidationError):
            ticket.write({'assignee_id': self.specialist.id, 'state': 'closed'})
        ticket.write({'assignee_id': self.specialist.id})
        ticket.action_assign()
        ticket.with_user(self.specialist).action_start()
        ticket.with_user(self.specialist).action_resolve()
        self.assertEqual(ticket.state, 'resolved')
        self.assertTrue(ticket.resolved_at)
        self.assertEqual(ticket.sla_status, 'met')
        ticket.action_close()
        self.assertEqual(ticket.state, 'closed')
