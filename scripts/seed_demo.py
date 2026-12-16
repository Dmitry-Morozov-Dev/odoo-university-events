"""Заполнение учебной базы демонстрационными данными через XML-RPC.

Создает пользователей с ролями и часть мероприятий/регистраций.
Все операции выполняются под учетными записями соответствующих ролей,
поэтому проходят те же проверки ORM, что и действия в интерфейсе.
Пароли учебные, см. README.md.
"""
import sys
import xmlrpc.client

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8070'
DB = 'univ_events'
ADMIN = ('d.morozov@vlsu.local', 'Morozov-2026')
USER_PASSWORD = 'Lab-2026'

common = xmlrpc.client.ServerProxy(URL + '/xmlrpc/2/common')
models = xmlrpc.client.ServerProxy(URL + '/xmlrpc/2/object', allow_none=True)


def login(creds):
    uid = common.authenticate(DB, creds[0], creds[1], {})
    assert uid, creds[0]
    return uid, creds[1]


def call(creds, model, method, *args, **kw):
    uid, pwd = creds
    return models.execute_kw(DB, uid, pwd, model, method, list(args), kw)


adm = login(ADMIN)


def ref(xmlid):
    module, name = xmlid.split('.')
    return call(adm, 'ir.model.data', 'search_read',
                [('module', '=', module), ('name', '=', name)],
                fields=['res_id'])[0]['res_id']


# компания и администратор
call(adm, 'res.company', 'write', [1], {'name': 'ВлГУ', 'city': 'Владимир'})
call(adm, 'res.users', 'write', [adm[0]], {'name': 'Морозов Дмитрий'})

g = {k: ref(v) for k, v in {
    'participant': 'univ_events.group_univ_participant',
    'organizer': 'univ_events.group_univ_organizer',
    'requester': 'edu_helpdesk.group_helpdesk_user',
    'specialist': 'edu_helpdesk.group_helpdesk_specialist',
}.items()}

USERS = [
    ('Иванова Анна', 'a.ivanova@vlsu.local', ['organizer']),
    ('Смирнов Павел', 'p.smirnov@vlsu.local', ['organizer']),
    ('Петров Алексей', 'a.petrov@vlsu.local', ['participant', 'requester']),
    ('Ким Денис', 'd.kim@vlsu.local', ['participant']),
    ('Соколова Мария', 'm.sokolova@vlsu.local', ['participant', 'specialist']),
]
users = {}
for name, login_, roles in USERS:
    found = call(adm, 'res.users', 'search', [('login', '=', login_)])
    vals = {'name': name, 'login': login_, 'email': login_,
            'password': USER_PASSWORD,
            'group_ids': [(4, g[r]) for r in roles]}
    if found:
        call(adm, 'res.users', 'write', found, vals)
        users[login_] = found[0]
    else:
        users[login_] = call(adm, 'res.users', 'create', vals)
print('users', users)

ivanova = login(('a.ivanova@vlsu.local', USER_PASSWORD))
smirnov = login(('p.smirnov@vlsu.local', USER_PASSWORD))
petrov = login(('a.petrov@vlsu.local', USER_PASSWORD))
kim = login(('d.kim@vlsu.local', USER_PASSWORD))
sokolova = login(('m.sokolova@vlsu.local', USER_PASSWORD))


def event(creds, name, etype, start, end, location, limit, descr=''):
    return call(creds, 'univ.event', 'create', {
        'name': name, 'event_type': etype, 'date_start': start,
        'date_end': end, 'location': location, 'seats_limit': limit,
        'description': descr})


def register(creds, event_id, ptype='student', group=''):
    return call(creds, 'univ.event.registration', 'create', {
        'event_id': event_id, 'participant_type': ptype, 'study_group': group})


# время в UTC (Москва = UTC+3)
e1 = event(ivanova, 'Олимпиада по программированию ВлГУ-2026', 'olympiad',
           '2026-12-21 07:00:00', '2026-12-21 12:00:00', 'Корпус 3, ауд. 401', 2,
           'Командная олимпиада для студентов магистратуры.')
call(ivanova, 'univ.event', 'action_open', [e1])
register(kim, e1, 'student', 'ПРИм-126')
register(sokolova, e1, 'employee', 'Кафедра ИСПИ')

e2 = event(smirnov, 'Конференция «Программная инженерия - 2026»', 'conference',
           '2026-12-17 06:00:00', '2026-12-17 14:00:00', 'Актовый зал, корпус 1', 40,
           'Секции: архитектура ПО, тестирование, DevOps.')
call(smirnov, 'univ.event', 'action_open', [e2])
register(petrov, e2, 'student', 'ПРИм-126')
register(kim, e2, 'student', 'ПРИм-126')
r3 = register(sokolova, e2, 'employee', 'Кафедра ИСПИ')
call(smirnov, 'univ.event', 'action_close_registration', [e2])
call(smirnov, 'univ.event.registration', 'action_attend', [r3])

e3 = event(smirnov, 'Мастер-класс «Docker для разработчика»', 'workshop',
           '2026-12-10 11:00:00', '2026-12-10 14:00:00', 'Корпус 3, ауд. 316', 15,
           'Практика: Dockerfile, Docker Compose, тома.')
call(smirnov, 'univ.event', 'action_open', [e3])
ra = register(petrov, e3, 'student', 'ПРИм-126')
rb = register(kim, e3, 'student', 'ПРИм-126')
call(smirnov, 'univ.event', 'action_close_registration', [e3])
call(smirnov, 'univ.event.registration', 'action_attend', [ra, rb])
call(smirnov, 'univ.event', 'action_done', [e3])

e4 = event(smirnov, 'Зимний спортивный праздник', 'sport',
           '2026-12-26 08:00:00', '2026-12-26 11:00:00', 'Стадион ВлГУ', 100)
call(smirnov, 'univ.event', 'action_open', [e4])
register(kim, e4, 'student', 'ПРИм-126')
call(smirnov, 'univ.event', 'action_cancel', [e4])

e5 = event(ivanova, 'Новогодний концерт студенческого клуба', 'culture',
           '2026-12-25 15:00:00', '2026-12-25 18:00:00', 'Дворец культуры ВлГУ', 120)
call(ivanova, 'univ.event', 'action_open', [e5])
register(sokolova, e5, 'employee', 'Кафедра ИСПИ')

# учебная служба поддержки (сквозной пример)
cat_net = ref('edu_helpdesk.category_network')
cat_sw = ref('edu_helpdesk.category_software')
t1 = call(petrov, 'edu.helpdesk.ticket', 'create', {
    'name': 'Нет подключения к VPN', 'description': 'Ошибка авторизации при подключении к VPN университета.',
    'category_id': cat_net, 'priority': 'high'})
t2 = call(petrov, 'edu.helpdesk.ticket', 'create', {
    'name': 'Не запускается IDE в ауд. 316', 'description': 'PyCharm закрывается при старте.',
    'category_id': cat_sw, 'priority': 'normal'})
call(adm, 'edu.helpdesk.ticket', 'write', [t1], {'assignee_id': users['m.sokolova@vlsu.local']})
call(adm, 'edu.helpdesk.ticket', 'action_assign', [t1])
call(sokolova, 'edu.helpdesk.ticket', 'action_start', [t1])
print('done', e1, e2, e3, e4, e5, t1, t2)
