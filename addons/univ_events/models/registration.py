from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

REGISTRATION_STATES = [
    ('confirmed', 'Зарегистрирован'),
    ('attended', 'Присутствовал'),
    ('cancelled', 'Отменена'),
]

ALLOWED_TRANSITIONS = {
    'confirmed': ['attended', 'cancelled'],
    'attended': [],
    'cancelled': ['confirmed'],
}

ACTIVE_STATES = ('confirmed', 'attended')


class UnivEventRegistration(models.Model):
    _name = 'univ.event.registration'
    _description = 'Регистрация участника'
    _order = 'registration_date desc, id desc'

    event_id = fields.Many2one(
        'univ.event', string='Мероприятие', required=True,
        ondelete='cascade', index=True)
    participant_id = fields.Many2one(
        'res.users', string='Участник', required=True, index=True,
        default=lambda self: self.env.user, ondelete='restrict')
    participant_type = fields.Selection([
        ('student', 'Студент'),
        ('employee', 'Сотрудник'),
    ], string='Категория участника', required=True, default='student')
    study_group = fields.Char(string='Группа / подразделение')
    registration_date = fields.Datetime(
        string='Дата регистрации', default=fields.Datetime.now,
        readonly=True, copy=False)
    state = fields.Selection(
        REGISTRATION_STATES, string='Статус', default='confirmed',
        required=True, readonly=True, copy=False,
        group_expand='_expand_states')
    event_state = fields.Selection(
        related='event_id.state', string='Состояние мероприятия')
    event_date_start = fields.Datetime(
        related='event_id.date_start', string='Начало мероприятия')
    organizer_id = fields.Many2one(
        related='event_id.organizer_id', string='Организатор')

    @api.depends('event_id', 'participant_id')
    def _compute_display_name(self):
        for reg in self:
            reg.display_name = '%s - %s' % (
                reg.participant_id.name or '', reg.event_id.name or '')

    def _expand_states(self, states, domain):
        return [key for key, _label in REGISTRATION_STATES]

    # ---------- ограничения ----------

    @api.constrains('event_id', 'participant_id', 'state')
    def _check_duplicate(self):
        Registration = self.sudo()
        for reg in self:
            if reg.state == 'cancelled':
                continue
            duplicate = Registration.search_count([
                ('id', '!=', reg.id),
                ('event_id', '=', reg.event_id.id),
                ('participant_id', '=', reg.participant_id.id),
                ('state', '!=', 'cancelled'),
            ])
            if duplicate:
                raise ValidationError(
                    'Участник %s уже зарегистрирован на мероприятие «%s».'
                    % (reg.participant_id.name, reg.event_id.name))

    @api.constrains('event_id', 'state')
    def _check_seats_limit(self):
        Registration = self.sudo()
        for event in self.sudo().mapped('event_id'):
            count = Registration.search_count([
                ('event_id', '=', event.id),
                ('state', 'in', ACTIVE_STATES),
            ])
            if count > event.seats_limit:
                raise ValidationError(
                    'На мероприятие «%s» нет свободных мест (лимит %s).'
                    % (event.name, event.seats_limit))

    # ---------- проверка прав ----------

    def _is_event_admin(self):
        return self.env.su or self.env.user.has_group(
            'univ_events.group_univ_admin')

    def _is_organizer(self):
        return self.env.su or self.env.user.has_group(
            'univ_events.group_univ_organizer')

    def _can_manage_event(self, event):
        return self._is_event_admin() or (
            self._is_organizer() and event.organizer_id == self.env.user)

    # ---------- CRUD ----------

    @api.model_create_multi
    def create(self, vals_list):
        Event = self.env['univ.event'].sudo()
        for vals in vals_list:
            event = Event.browse(vals.get('event_id'))
            if not event.exists():
                raise ValidationError('Не указано мероприятие.')
            participant = vals.get('participant_id') or self.env.uid
            if participant != self.env.uid and not self._can_manage_event(event):
                raise AccessError('Участник может зарегистрировать только себя.')
            if event.state != 'open':
                raise ValidationError(
                    'Регистрация на мероприятие «%s» недоступна: '
                    'состояние «%s».'
                    % (event.name, dict(event._fields['state'].selection)[event.state]))
            vals['participant_id'] = participant
            vals['state'] = 'confirmed'
        return super().create(vals_list)

    def write(self, vals):
        if self.env.su:
            return super().write(vals)
        if {'event_id', 'participant_id', 'registration_date'} & set(vals) \
                and not self._is_event_admin():
            raise AccessError('Мероприятие и участника в регистрации изменить нельзя.')
        labels = dict(REGISTRATION_STATES)
        for reg in self:
            manager = self._can_manage_event(reg.event_id)
            if not manager:
                if reg.participant_id != self.env.user:
                    raise AccessError('Чужую регистрацию изменять нельзя.')
                if set(vals) - {'state', 'participant_type', 'study_group'}:
                    raise AccessError('Участник может изменить только свои данные и отменить регистрацию.')
            new_state = vals.get('state', reg.state)
            if new_state == reg.state:
                continue
            if new_state not in ALLOWED_TRANSITIONS[reg.state]:
                raise ValidationError(
                    'Недопустимый переход регистрации: «%s» -> «%s».'
                    % (labels[reg.state], labels[new_state]))
            event_state = reg.event_id.state
            if new_state == 'attended':
                if not manager:
                    raise AccessError('Отметить присутствие может только организатор мероприятия.')
                if event_state not in ('closed', 'done'):
                    raise ValidationError(
                        'Присутствие отмечается после закрытия регистрации.')
            elif new_state == 'confirmed':
                if not manager:
                    raise AccessError('Восстановить регистрацию может только организатор.')
                if event_state != 'open':
                    raise ValidationError('Регистрация на мероприятие уже закрыта.')
            elif new_state == 'cancelled' and event_state == 'done':
                raise ValidationError('Мероприятие уже проведено, регистрацию отменить нельзя.')
        return super().write(vals)

    # ---------- действия кнопок ----------

    def action_cancel(self):
        self.write({'state': 'cancelled'})
        return True

    def action_attend(self):
        self.write({'state': 'attended'})
        return True

    def action_confirm(self):
        self.write({'state': 'confirmed'})
        return True
