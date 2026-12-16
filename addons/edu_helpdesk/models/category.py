from odoo import fields, models


class HelpdeskCategory(models.Model):
    _name = 'edu.helpdesk.category'
    _description = 'Категория обращения'
    _order = 'name'

    name = fields.Char(string='Категория', required=True)
    description = fields.Text(string='Описание')
    active = fields.Boolean(string='Активна', default=True)
    ticket_ids = fields.One2many(
        'edu.helpdesk.ticket', 'category_id', string='Обращения'
    )
