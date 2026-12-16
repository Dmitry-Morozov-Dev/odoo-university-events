from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

EVENT_STATES = [
    ('draft', 'Черновик'),
    ('open', 'Регистрация открыта'),
    ('closed', 'Регистрация закрыта'),
    ('done', 'Проведено'),
    ('cancel', 'Отменено'),
]

# Допустимые переходы состояний мероприятия
ALLOWED_TRANSITIONS = {
    'draft': ['open', 'cancel'],
    'open': ['closed', 'cancel'],
    'closed': ['open', 'done', 'cancel'],
    'done': [],
    'cancel': ['draft'],
}


class UnivEvent(models.Model):
    _name = 'univ.event'
    _description = 'Университетское мероприятие'
    _order = 'date_start desc, id desc'

    name = fields.Char(string='Название', required=True)
    event_type = fields.Selection([
        ('lecture', 'Открытая лекция'),
        ('conference', 'Конференция'),
        ('olympiad', 'Олимпиада'),
        ('workshop', 'Мастер-класс'),
        ('culture', 'Культурное мероприятие'),
        ('sport', 'Спортивное мероприятие'),
    ], string='Тип', required=True, default='lecture')
    date_start = fields.Datetime(string='Начало', required=True)
    date_end = fields.Datetime(string='Окончание', required=True)
    location = fields.Char(string='Место проведения', required=True)
    seats_limit = fields.Integer(string='Лимит мест', required=True, default=30)
    organizer_id = fields.Many2one(
        'res.users', string='Организатор', required=True,
        default=lambda self: self.env.user, ondelete='restrict', index=True)
    description = fields.Text(string='Описание')
    state = fields.Selection(
        EVENT_STATES, string='Состояние', default='draft',
        required=True, readonly=True, copy=False,
        group_expand='_expand_states')
    registration_ids = fields.One2many(
        'univ.event.registration', 'event_id', string='Регистрации')
    registered_count = fields.Integer(
        string='Зарегистрировано', compute='_compute_seats',
        store=True, compute_sudo=True)
    seats_available = fields.Integer(
        string='Свободные места', compute='_compute_seats',
        store=True, compute_sudo=True)
    fill_rate = fields.Float(
        string='Заполненность, %', compute='_compute_seats',
        store=True, compute_sudo=True)
    is_registered = fields.Boolean(
        string='Я зарегистрирован', compute='_compute_is_registered')

    _check_seats_positive = models.Constraint(
        'CHECK(seats_limit > 0)', 'Лимит мест должен быть больше нуля.')

    # ---------- вычисляемые поля ----------

    @api.depends('seats_limit', 'registration_ids.state')
    def _compute_seats(self):
        for event in self:
            count = len(event.registration_ids.filtered(
                lambda r: r.state in ('confirmed', 'attended')))
            event.registered_count = count
            event.seats_available = max(event.seats_limit - count, 0)
            event.fill_rate = (100.0 * count / event.seats_limit
                               if event.seats_limit > 0 else 0.0)

    @api.depends_context('uid')
    def _compute_is_registered(self):
        regs = self.env['univ.event.registration'].sudo().search([
            ('event_id', 'in', self.ids),
            ('participant_id', '=', self.env.uid),
            ('state', '!=', 'cancelled'),
        ])
        registered = set(regs.mapped('event_id').ids)
        for event in self:
            event.is_registered = event.id in registered

    def _expand_states(self, states, domain):
        # колонки Kanban в порядке жизненного цикла
        return [key for key, _label in EVENT_STATES]

    # ---------- ограничения ----------

    @api.constrains('date_start', 'date_end')
    def _check_dates(self):
        for event in self:
            if event.date_start and event.date_end \
                    and event.date_end < event.date_start:
                raise ValidationError(
                    'Дата окончания не может быть раньше даты начала.')

    @api.constrains('seats_limit')
    def _check_limit_not_below_registered(self):
        Registration = self.env['univ.event.registration'].sudo()
        for event in self:
            count = Registration.search_count([
                ('event_id', '=', event.id),
                ('state', 'in', ('confirmed', 'attended')),
            ])
            if count > event.seats_limit:
                raise ValidationError(
                    'Лимит мест (%s) меньше числа уже зарегистрированных '
                    'участников (%s).' % (event.seats_limit, count))

    # ---------- проверка прав ----------

    def _is_event_admin(self):
        return self.env.su or self.env.user.has_group(
            'univ_events.group_univ_admin')

    def _is_organizer(self):
        return self.env.su or self.env.user.has_group(
            'univ_events.group_univ_organizer')

    def _check_manage_rights(self):
        """Серверная проверка: управлять мероприятием может администратор
        или организатор этого мероприятия."""
        if self._is_event_admin():
            return
        if not self._is_organizer():
            raise AccessError(
                'Управлять мероприятиями могут только организаторы '
                'и администраторы.')
        foreign = self.filtered(lambda e: e.organizer_id != self.env.user)
        if foreign:
            raise AccessError(
                'Можно управлять только своими мероприятиями. '
                'Мероприятие «%s» принадлежит другому организатору.'
                % foreign[0].name)

    # ---------- CRUD ----------

    @api.model_create_multi
    def create(self, vals_list):
        if not self._is_organizer():
            raise AccessError('Создавать мероприятия могут только организаторы.')
        admin = self._is_event_admin()
        for vals in vals_list:
            vals['state'] = 'draft'
            if not admin:
                vals['organizer_id'] = self.env.uid
        return super().create(vals_list)

    def write(self, vals):
        self._check_manage_rights()
        admin = self._is_event_admin()
        if 'organizer_id' in vals and not admin:
            raise AccessError('Сменить организатора может только администратор.')
        labels = dict(EVENT_STATES)
        new_state = vals.get('state')
        for event in self:
            if set(vals) - {'state'} and event.state in ('done', 'cancel') \
                    and not admin:
                raise ValidationError(
                    'Проведенное или отмененное мероприятие изменять нельзя.')
            if new_state and new_state != event.state:
                if new_state not in ALLOWED_TRANSITIONS[event.state]:
                    raise ValidationError(
                        'Недопустимый переход: «%s» -> «%s».'
                        % (labels[event.state], labels[new_state]))
                if event.state == 'cancel' and not admin:
                    raise AccessError(
                        'Вернуть отмененное мероприятие в черновик может '
                        'только администратор.')
        res = super().write(vals)
        if new_state == 'cancel':
            # при отмене мероприятия активные регистрации отменяются
            self.sudo().registration_ids.filtered(
                lambda r: r.state == 'confirmed').write({'state': 'cancelled'})
        return res

    def unlink(self):
        self._check_manage_rights()
        if any(e.state != 'draft' for e in self) and not self._is_event_admin():
            raise ValidationError('Удалить можно только мероприятие в черновике.')
        return super().unlink()

    # ---------- действия кнопок ----------

    def action_open(self):
        self.write({'state': 'open'})
        return True

    def action_close_registration(self):
        self.write({'state': 'closed'})
        return True

    def action_done(self):
        self.write({'state': 'done'})
        return True

    def action_cancel(self):
        self.write({'state': 'cancel'})
        return True

    def action_draft(self):
        self.write({'state': 'draft'})
        return True

    def action_register(self):
        """Регистрация текущего пользователя на мероприятие."""
        self.ensure_one()
        self.env['univ.event.registration'].create({'event_id': self.id})
        return True

    def action_view_registrations(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Регистрации',
            'res_model': 'univ.event.registration',
            'view_mode': 'list,kanban,form',
            'domain': [('event_id', '=', self.id)],
            'context': {'default_event_id': self.id},
        }
