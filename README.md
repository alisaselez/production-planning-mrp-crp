# production-planning-mrp-crp
# Production Planning Automation Using Python and PostgreSQL (MRP/CRP)

## Project Overview

This project focuses on automating production planning processes using Python and PostgreSQL.

The solution implements Material Requirements Planning (MRP) and Capacity Requirements Planning (CRP) to calculate material requirements, schedule manufacturing operations, and allocate production workload across available equipment.

The planning algorithm considers customer orders, delivery dates, production priorities, manufacturing routes, equipment productivity, and resource availability.

## Technologies Used

- Python
- PostgreSQL
- SQL
- psycopg2
- CSV

## Key Features

### 1. Database Integration
- Connected Python to PostgreSQL using psycopg2.
- Retrieved production orders, product specifications, manufacturing operations, equipment characteristics, and production calendar data.

### 2. Production Scheduling
- Implemented backward production scheduling based on order delivery dates and priorities.
- Considered manufacturing routes and operation sequences.
- Accounted for equipment availability and production capacity.
- Calculated required processing time for each manufacturing operation.

### 3. Material Requirements Planning (MRP)
- Calculated material requirements in tons and units.
- Determined processing hours for each manufacturing operation.
- Generated daily production planning reports.

### 4. Capacity Requirements Planning (CRP)
- Calculated equipment workload by production order.
- Allocated processing hours across available production resources.
- Generated daily equipment utilization reports.

### 5. Data Export
Generated CSV reports for further analysis and visualization.

## Database Structure

The solution retrieves data from the following PostgreSQL tables:

- `scm.products` — product specifications, unit weight, and tolerances.
- `scm.resources` — production equipment and productivity.
- `scm.sales_orders` — customer orders, quantities, priorities, and delivery dates.
- `scm.customers` — customer information.
- `scm.standard_operations` — manufacturing operations and production routes.
- `scm.calendar` — daily equipment availability.

## Project Structure

| File | Description |
|---|---|
| `analyze_db.py` | Main Python script implementing MRP and CRP calculations. |
| `mrp_tons_postgres_variant_15.csv` | Daily material requirements in tons. |
| `mrp_units_postgres_variant_15.csv` | Daily material requirements in units. |
| `mrp_hours_postgres_variant_15.csv` | Daily production hours by operation. |
| `crp_hours_postgres_variant_15.csv` | Daily equipment workload by production order. |

## Planning Period

April 1–30, 2025.

## How It Works

1. Connects to the PostgreSQL database and retrieves production data.
2. Processes customer orders according to their priorities and delivery dates.
3. Calculates material requirements and determines production quantities.
4. Schedules manufacturing operations based on equipment capacity and availability.
5. Generates MRP and CRP reports.
6. Exports planning results into CSV files.

## Project Objective

To apply Python programming and relational database technologies to automate production planning, improve resource allocation, and support production scheduling decisions.
## Installation and Usage

### Requirements

- Python 3.9+
- PostgreSQL
- psycopg2-binary

### Installation

Install the required Python package:

```bash
pip install -r requirements.txt
```

### Database Configuration

Create environment variables using the `.env.example` file as a reference.

Configure the following parameters:

- PGDATABASE
- PGUSER
- PGPASSWORD
- PGHOST
- PGPORT

Do not publish database credentials or private configuration files.

### Running the Project

After configuring the PostgreSQL connection and preparing the required database tables, run:

```bash
python analyze_db.py
```

The script generates four CSV reports containing MRP and CRP planning results.
