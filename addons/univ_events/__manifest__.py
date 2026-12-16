{
    'name': 'Университетские мероприятия',
    'version': '19.0.1.0.0',
    'summary': 'Мероприятия университета, участники и регистрация',
    'description': 'Индивидуальное задание, вариант 11: учет мероприятий, '
                   'регистрация участников, лимит мест, роли и права доступа.',
    'author': 'Морозов Д.Д., ПРИм-126',
    'category': 'Services',
    'license': 'LGPL-3',
    'depends': ['base'],
    'data': [
        'security/univ_events_security.xml',
        'security/ir.model.access.csv',
        'views/event_views.xml',
        'views/registration_views.xml',
        'views/univ_events_menus.xml',
    ],
    'application': True,
    'installable': True,
    'auto_install': False,
}
