import csv
from collections import defaultdict
from datetime import date, timedelta
from math import ceil
from pathlib import Path

import psycopg2


PLAN_START_DATE = date(2025, 4, 1) #границы планового периода
PLAN_END_DATE = date(2025, 4, 30)
OUTPUT_DIR = Path(__file__).resolve().parent #путь где все сохраняется
VARIANT_LABEL = "Вариант 15" 


DB_CONFIG = {
    "dbname": "postgres",
    "user": "postgres",
    "password": "Alisastudent",
    "host": "localhost",
    "port": "5432",
}


def get_all_dates(): #функция возвращает список всех дат апреля с 01 по 30
    dates = [] #создаем список дат
    current_date = PLAN_START_DATE
    while current_date <= PLAN_END_DATE:
        dates.append(current_date) #сохраняем каждую нрвую дату в рамках границ
        current_date = current_date + timedelta(days=1) #к тек дате 01.04 добавляем +1 день
    return dates


def format_hours_excel(value): #для crp форматирование
    value = round(value, 4) 
    if value == int(value):
        return str(int(value))
    return f"{value:.4f}".rstrip("0").rstrip(".").replace(".", ",") #обрезаем нули, заменяем точку на запятую


def format_excel_text(value, digits=2): #форматирование для mrp отчетов, для excel
    value = round(value, digits) # округ до нужного числа знако
    near_int = round(value) #запоминаем ближайшее целое
    if digits <= 2 and abs(value - near_int) <= 0.01:
        return str(int(near_int))  #вовзвращаем целым числом
    if value == int(value):
        return str(int(value))
    return f"{value:.{digits}f}".rstrip("0").rstrip(".").replace(".", ",") 


conn = psycopg2.connect(**DB_CONFIG) #не как словарь, а как переменные
cursor = conn.cursor()


cursor.execute(
    """
    SELECT product_id, product_name, unit_weight, tolerance
    FROM scm.products
    ORDER BY product_id
    """
)
products = {} #словарь-продукты
for row in cursor.fetchall(): #возвр все строки результата
    products[row[0]] = { #ключ - product_id
        "product_name": row[1], 
        "unit_weight": float(row[2]),
        "tolerance": float(row[3]),
    }


cursor.execute(
    """
    SELECT resource_id, resource_name, COALESCE(res_short_name, resource_name) 
    FROM scm.resources
    ORDER BY resource_id
    """
)
resources = {} #агрегаты - словарь
for row in cursor.fetchall():
    resources[row[0]] = {
        "resource_name": row[1],
        "resource_short_name": row[2],
    }


cursor.execute( 
    """
    SELECT
        so.so_id,
        c.customer_name,
        so.product_id,
        so.quantity,
        so.total_weight,
        so.due_date,
        so.priority
    FROM scm.sales_orders so
    JOIN scm.customers c
        ON c.customer_id = so.customer_id
    ORDER BY so.priority, so.due_date, so.so_id
    """
)
orders = [] #список - заказы (порядок)
for row in cursor.fetchall():
    orders.append(
        {
            "so_id": row[0],
            "customer_name": row[1],
            "product_id": row[2],
            "quantity": float(row[3]),
            "total_weight": float(row[4]),
            "due_date": row[5],
            "priority": int(row[6]),
        }
    )
for order in orders:
    if order["so_id"] == "SO1002":
        print("SO1002 из Python:", order)

cursor.execute( #отправляем запрос в базу
    """
    SELECT
        so.operation_id,
        so.product_id,
        so.operation_sequence,
        so.operation_name,
        so.resource_id,
        so.yield_rate,
        r.productivity_tph
    FROM scm.standard_operations so
    JOIN scm.resources r
        ON r.resource_id = so.resource_id
    ORDER BY so.product_id, so.operation_sequence
    """
)
operations = [] #список - операции (join с ресурсами, чтобы сразу получить производ.)
for row in cursor.fetchall(): # забираем все строки результата в виде списка кортежей
    operations.append(
        {
            "operation_id": row[0],
            "product_id": row[1],
            "operation_sequence": int(row[2]),
            "operation_name": row[3],
            "resource_id": row[4],
            "yield_rate": float(row[5]),
            "productivity": float(row[6]),
        }
    )


calendar_dict = {} #словарь - календарь доступности агрегатов
for current_date in get_all_dates(): 
    for resource_id in resources:
        calendar_dict[(current_date, resource_id)] = 23.0 #наполняем значением 23 ч по всем агрегатам (дата,агрегат)
#запрос дней-исключений 
cursor.execute(
    """
    SELECT production_date, resource_id, available_hours
    FROM scm.calendar
    WHERE production_date BETWEEN %s AND %s
    ORDER BY production_date, resource_id
    """,
    (PLAN_START_DATE, PLAN_END_DATE),
)
for row in cursor.fetchall(): #перезаписываем дни - исключения 
    calendar_dict[(row[0], row[1])] = float(row[2])

cursor.close()
conn.close()

#группировка операций по продукту
operations_by_product = defaultdict(list)  #автословарь, нет продукта(ключа) - пустой список
for operation in operations:
    operations_by_product[operation["product_id"]].append(operation) #добавляем операцию в список продукта

for product_id in operations_by_product: #цикл по всем продуктам
    operations_by_product[product_id].sort( 
        key=lambda x: x["operation_sequence"], #задаем параметр сортировки (по номеру шага)
        reverse=True, #сортируем по убыванию (переворачиваем)
    )


mrp_results = [] # список - записи плана по мере расчета
order_day_hours = {} #словарь - отслеживаем занятые часы по агрегатам по заказам

for order in orders: #перебираем заказы 
    so_id = order["so_id"]
    product_id = order["product_id"]
    product = products[product_id] 
    unit_weight = product["unit_weight"] #вес 1 рулона
    tolerance = product["tolerance"] #допуск
    target_weight = order["total_weight"] #вес заказа 

    units = round(target_weight / unit_weight) #рулоны + округ
    current_weight = units * unit_weight #плановый вес сдачи 
    if abs(target_weight - current_weight) > tolerance:
        units = ceil(target_weight / unit_weight)
        current_weight = units * unit_weight #проверка допуска, если нет, то на 1 рулон больше

    latest_allowed_date = order["due_date"] #самая поздняя дата для операции (обновление после каждой операции)
    route = operations_by_product[product_id] #маршрут продукта

    for operation in route:  #перебор операций маршрута - достаем праметры
        operation_id = operation["operation_id"]
        operation_name = operation["operation_name"]
        resource_id = operation["resource_id"]
        productivity = operation["productivity"]
        yield_rate = operation["yield_rate"]

        current_date = latest_allowed_date #записывает стартовую дату для операции

        input_weight = current_weight / yield_rate #считаем вес на входе с учетом годного и кратности рулону
        input_units = ceil(input_weight / unit_weight) #в рулоны (кол-во рулонов на выходе тек операции)
        input_weight = input_units * unit_weight #входной вес, кратный рулону
        required_hours = input_weight / productivity #часы на операцию
        operation_dates = [] #список дат где разместиться эта операция

        while required_hours > 0.0000001: #цикл размещения часов в календаре
            free_resource_hours = calendar_dict.get((current_date, resource_id), 23.0) #сколько часов cвободно на агрегате в этот день
            used_order_hours = order_day_hours.get((so_id, current_date), 0.0) #сколько заказ занял в день суммарно по всем агрегатам
            free_order_hours = max(0.0, 24.0 - used_order_hours) #сколько ещё можно добавить к заказку (правило 24)
            free_today = min(free_resource_hours, free_order_hours) #реально достпуное время (24 и 23)

            if free_today > 0.0000001: 
                used_hours = min(required_hours, free_today) #сколько возьмем - минимум сколько нужно и сколько доступно
                calendar_dict[(current_date, resource_id)] = free_resource_hours - used_hours #обновляем остаток на агрегате (минус занятые часы) и записываем
                order_day_hours[(so_id, current_date)] = used_order_hours + used_hours #накапливаем счётчик заказа в день (+ только что использованные часы)

                produced_weight = used_hours * productivity 
                produced_units = produced_weight / unit_weight 

                mrp_results.append(  #сохраняем запись в список
                    {
                        "sales_order_id": so_id,
                        "operation_id": operation_id,
                        "resource_id": resource_id,
                        "material_name": operation_name,
                        "resource_name": resources[resource_id]["resource_name"],
                        "quantity": produced_units,
                        "weight": produced_weight,
                        "ready_date": current_date,
                        "hours": used_hours,
                    }
                )
                operation_dates.append(current_date) #запоминаем дату в которую разместили

                required_hours = required_hours - used_hours #уменьшаем остаток часов которые еще нужно разместить

            if required_hours > 0.0000001: #проверяем  остались ли ещё нераспред часы
                if current_date <= PLAN_START_DATE: #проверка границы плана
                    free_resource_hours = calendar_dict.get((PLAN_START_DATE, resource_id), 23.0) #берем тек состояние для агрегата
                    used_order_hours = order_day_hours.get((so_id, PLAN_START_DATE), 0.0) # и заказа и сколько там ещё свободно и сколько заказ уже занял
                    used_hours = required_hours #фиксируем оставшийся остаток на 01.04 принудительно, даже если нет места

                    calendar_dict[(PLAN_START_DATE, resource_id)] = free_resource_hours - used_hours #обновляем календарь на 01.04
                    order_day_hours[(so_id, PLAN_START_DATE)] = used_order_hours + used_hours #обнволяем счетчик заказа на 01.04

                    produced_weight = used_hours * productivity #считаем тонны для этого остатка
                    produced_units = produced_weight / unit_weight #рулоны

                    mrp_results.append(  #сохраняем запись с датой 01.04 - план остается в рамках апреля
                        {
                            "sales_order_id": so_id,
                            "operation_id": operation_id,
                            "resource_id": resource_id,
                            "material_name": operation_name,
                            "resource_name": resources[resource_id]["resource_name"],
                            "quantity": produced_units,
                            "weight": produced_weight,
                            "ready_date": PLAN_START_DATE,
                            "hours": used_hours,
                        }
                    )
                    operation_dates.append(PLAN_START_DATE) #запоминаем, что разместилось на 01.04
                    required_hours = 0 #обнуляем остаток и выходим из цикла
                else:
                    current_date = current_date - timedelta(days=1) #если граница не достигнута - сдвигаемся на один день назад

        if operation_dates: #проверка, что список не пустой
            latest_allowed_date = max(operation_dates) #берем последнюю из дат где разместилась операция
        current_weight = input_weight #передаем вес след операции


tons = defaultdict(lambda: defaultdict(list)) #три словаря в словаре (автословаря) для отчетов
units = defaultdict(lambda: defaultdict(list))
hours = defaultdict(lambda: defaultdict(list))

for row in mrp_results: #перебираем все записи плана и расскладываем по трем словарям
    material = row["material_name"]
    ready_date = row["ready_date"] #ключ - дата и название
    tons[material][ready_date].append(row["weight"]) #добавляем новую запись, значения
    units[material][ready_date].append(row["quantity"])
    hours[material][ready_date].append(row["hours"])

#три пустых списка - строки для csv
mrp_tons_rows = []
mrp_units_rows = []
mrp_hours_rows = []

for material in sorted(tons): #перебираем названия операций в алфавитном порядке
    row = {f"Материал ({VARIANT_LABEL}, PostgreSQL)": material} #словарь для одной строки таблицы - заголовок
    for current_date in get_all_dates(): #перебираем 30 дней апреля
        values = tons[material].get(current_date, []) #берем список значений для операции в этот день
        if values: 
            formatted = " + ".join(format_excel_text(value, 2) for value in values) #Форматируем каждое число через format_excel_text
            row[current_date.isoformat()] = f'="{formatted}"' #записываем в ячейку строки, дата как строка
        else:
            row[current_date.isoformat()] = "" #если нет данных - пустая строка
    mrp_tons_rows.append(row) #добавляем готовую строку в список

for material in sorted(units): #тоже самое для штук
    row = {f"Материал ({VARIANT_LABEL}, PostgreSQL)": material}
    for current_date in get_all_dates():
        values = units[material].get(current_date, [])
        if values:
            formatted = " + ".join(format_excel_text(value, 2) for value in values)
            row[current_date.isoformat()] = f'="{formatted}"'
        else:
            row[current_date.isoformat()] = ""
    mrp_units_rows.append(row)

for material in sorted(hours): #тоже самое для часов
    row = {f"Материал ({VARIANT_LABEL}, PostgreSQL)": material}
    for current_date in get_all_dates():
        values = hours[material].get(current_date, [])
        if values:
            formatted = " + ".join(format_excel_text(value, 4) for value in values)
            row[current_date.isoformat()] = f'="{formatted}"'
        else:
            row[current_date.isoformat()] = ""
    mrp_hours_rows.append(row)


crp_data = defaultdict(lambda: defaultdict(float)) #словарь в словаре для crp
for row in mrp_results: #перебираем план и накапливаем часы по парам (заказ,агрегат) и датам
    key = (row["sales_order_id"], row["resource_name"])
    crp_data[key][row["ready_date"]] += row["hours"] #обращение к внеш ключу + обращаемся к внутр и прибываем часы к текущей записи

crp_rows = [] #список для строк
all_order_ids = [order["so_id"] for order in orders] #список всех номеров заказов по приориету

for so_id in all_order_ids: #перебираем по приоритету заказы
    resource_names = sorted( #находим все агрегаты по заказу
        resource_name
        for current_so_id, resource_name in crp_data #перебираем все ключи
        if current_so_id == so_id #только строки тек. заказа
    )

    for resource_name in resource_names: #перебираем агрегаты этого заказа
        row = {
            f"Заказ / Агрегат ({VARIANT_LABEL}, PostgreSQL)": f"Заказ {so_id[2:]} | {resource_name}" #строка - заголовок
        }
        for current_date in get_all_dates(): #для каждого дня берем часы агрегата по заказу
            value = crp_data[(so_id, resource_name)].get(current_date, 0.0)
            if value > 0.0000001:
                row[current_date.isoformat()] = f'="{format_hours_excel(value)}"' #форматируем через format_hours_excel
            else:
                row[current_date.isoformat()] = ""
        crp_rows.append(row) #добавляем строку в список

    total_row = { #итоговая строка суммированных часов по заказку
        f"Заказ / Агрегат ({VARIANT_LABEL}, PostgreSQL)": f"Заказ {so_id[2:]} | ИТОГО часов" 
    }
    for current_date in get_all_dates(): #
        value = order_day_hours.get((so_id, current_date), 0.0) #точная сумма 
        if value > 0.0000001:
            total_row[current_date.isoformat()] = f'="{format_hours_excel(value)}"' #форматируем
        else:
            total_row[current_date.isoformat()] = ""
    crp_rows.append(total_row) #записываем

#список всех дат апреля как строк
date_columns = [current_date.isoformat() for current_date in get_all_dates()] 
#открываем файл для записи: если существует, перезаписываем
with open(OUTPUT_DIR / "mrp_tons_postgres_variant_15.csv", "w", encoding="utf-8-sig", newline="") as file:
    writer = csv.DictWriter(  #создаем объект для записи csv, напрямую из словарей
        file,
        fieldnames=[f"Материал ({VARIANT_LABEL}, PostgreSQL)"] + date_columns, #заголовок + список дат + порядок столбцов
        delimiter=";",
    )
    writer.writeheader() #записываем первую строку файла - заголовки столбцов
    writer.writerows(mrp_tons_rows) #записываем все строки данных сразу одним вызовом

with open(OUTPUT_DIR / "mrp_units_postgres_variant_15.csv", "w", encoding="utf-8-sig", newline="") as file:
    writer = csv.DictWriter(
        file,
        fieldnames=[f"Материал ({VARIANT_LABEL}, PostgreSQL)"] + date_columns,
        delimiter=";",
    )
    writer.writeheader()
    writer.writerows(mrp_units_rows)

with open(OUTPUT_DIR / "mrp_hours_postgres_variant_15.csv", "w", encoding="utf-8-sig", newline="") as file:
    writer = csv.DictWriter(
        file,
        fieldnames=[f"Материал ({VARIANT_LABEL}, PostgreSQL)"] + date_columns,
        delimiter=";",
    )
    writer.writeheader()
    writer.writerows(mrp_hours_rows)

with open(OUTPUT_DIR / "crp_hours_postgres_variant_15.csv", "w", encoding="utf-8-sig", newline="") as file:
    writer = csv.DictWriter(
        file,
        fieldnames=[f"Заказ / Агрегат ({VARIANT_LABEL}, PostgreSQL)"] + date_columns,
        delimiter=";",
    )
    writer.writeheader()
    writer.writerows(crp_rows)


print("Файлы для варианта 15 созданы:")
print("-", OUTPUT_DIR / "mrp_tons_postgres_variant_15.csv")
print("-", OUTPUT_DIR / "mrp_units_postgres_variant_15.csv")
print("-", OUTPUT_DIR / "mrp_hours_postgres_variant_15.csv")
print("-", OUTPUT_DIR / "crp_hours_postgres_variant_15.csv")
