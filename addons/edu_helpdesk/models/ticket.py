from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


class HelpdeskTicket(models.Model):
    _name = 'edu.helpdesk.ticket'
    _description = 'Обращение в службу поддержки'
    _order = 'create_date desc'

    SLA_HOURS = {'low': 72, 'normal': 48, 'high': 24, 'critical': 4}

    name = fields.Char(string='Тема', required=True)
    description = fields.Text(string='Описание', required=True)
    category_id = fields.Many2one(
        'edu.helpdesk.category', string='Категория',
        required=True, ondelete='restrict')
    requester_id = fields.Many2one(
        'res.users', string='Заявитель', required=True,
        default=lambda self: self.env.user, readonly=True)
    assignee_id = fields.Many2one('res.users', string='Исполнитель')
    priority = fields.Selection([
        ('low', 'Низкий'), ('normal', 'Обычный'),
        ('high', 'Высокий'), ('critical', 'Критический'),
    ], string='Приоритет', default='normal', required=True)
    state = fields.Selection([
        ('new', 'Новое'), ('assigned', 'Назначено'),
        ('progress', 'В работе'), ('resolved', 'Решено'),
        ('closed', 'Закрыто'),
    ], string='Состояние', default='new', required=True, readonly=True)
    sla_deadline = fields.Datetime(
        string='Срок SLA', compute='_compute_sla_deadline', store=True)
    resolved_at = fields.Datetime(
        string='Время решения', readonly=True, copy=False)
    sla_status = fields.Selection([
        ('on_time', 'В срок'), ('overdue', 'Просрочено'),
        ('met', 'SLA выполнен'), ('failed', 'SLA нарушен'),
    ], string='Статус SLA', compute='_compute_sla_status')

    @api.depends('create_date', 'priority')
    def _compute_sla_deadline(self):
        for ticket in self:
            start = ticket.create_date or fields.Datetime.now()
            hours = self.SLA_HOURS.get(ticket.priority, 48)
            ticket.sla_deadline = start + timedelta(hours=hours)

    @api.depends('sla_deadline', 'resolved_at')
    def _compute_sla_status(self):
        now = fields.Datetime.now()
        for ticket in self:
            if not ticket.sla_deadline:
                ticket.sla_status = False
            elif ticket.resolved_at:
                ticket.sla_status = ('met' if ticket.resolved_at
                                     <= ticket.sla_deadline else 'failed')
            else:
                ticket.sla_status = ('overdue' if now > ticket.sla_deadline
                                     else 'on_time')

    def _is_manager(self):
        return self.env.user.has_group('edu_helpdesk.group_helpdesk_manager')

    def _is_specialist(self):
        return self.env.user.has_group('edu_helpdesk.group_helpdesk_specialist')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not self._is_manager():
                vals['requester_id'] = self.env.uid
            vals.update({'state': 'new', 'assignee_id': False,
                         'resolved_at': False})
        return super().create(vals_list)

    def write(self, vals):
        manager = self._is_manager()
        if 'requester_id' in vals:
            raise AccessError('Заявителя изменить нельзя.')
        if 'priority' in vals and not manager:
            raise AccessError('Приоритет меняет только руководитель.')
        if 'assignee_id' in vals and not manager:
            raise AccessError('Назначать исполнителя может только руководитель.')
        if 'resolved_at' in vals:
            raise AccessError('Время решения заполняется системой.')
        if not manager:
            if not self._is_specialist():
                raise AccessError('Заявитель не может изменять обращения.')
            if set(vals) - {'state'}:
                raise AccessError('Специалист может менять только состояние.')
            if any(t.assignee_id != self.env.user for t in self):
                raise AccessError('Обращение назначено не вам.')
        for ticket in self:
            new_state = vals.get('state', ticket.state)
            assignee_id = vals.get('assignee_id', ticket.assignee_id.id)
            if assignee_id:
                user = self.env['res.users'].browse(assignee_id)
                if not user.has_group('edu_helpdesk.group_helpdesk_specialist'):
                    raise ValidationError('Исполнитель должен быть специалистом.')
            if new_state != 'new' and not assignee_id:
                raise ValidationError('Сначала назначьте исполнителя.')
            if new_state != ticket.state:
                allowed = {
                    'new': ['assigned'], 'assigned': ['progress'],
                    'progress': ['resolved'],
                    'resolved': ['closed', 'progress'], 'closed': [],
                }
                if new_state not in allowed[ticket.state]:
                    raise ValidationError('Недопустимый переход состояния.')
                if new_state in ('assigned', 'closed') and not manager:
                    raise AccessError('Требуется роль руководителя.')
            values = dict(vals)
            if new_state != ticket.state:
                if new_state == 'resolved':
                    values['resolved_at'] = fields.Datetime.now()
                elif new_state == 'progress':
                    values['resolved_at'] = False
            super(HelpdeskTicket, ticket).write(values)
        return True

    def action_assign(self):
        self.write({'state': 'assigned'})
        return True

    def action_start(self):
        self.write({'state': 'progress'})
        return True

    def action_resolve(self):
        self.write({'state': 'resolved'})
        return True

    def action_close(self):
        self.write({'state': 'closed'})
        return True

    def action_reopen(self):
        self.write({'state': 'progress'})
        return True
