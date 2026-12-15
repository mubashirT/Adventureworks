#!/usr/bin/env python3
"""Command-line equivalents of the Data management page."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from data_pipeline import generate_fake_data, load_star, truncate_star
from customer_scenarios import change_customer_address, make_customer_sale, update_product_pricing
from database_reset import reset_adventureworks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', choices=['postgres', 'sqlite'], required=True)
    parser.add_argument('--directory', type=Path, help='SQLite snapshot directory')
    commands = parser.add_subparsers(dest='command', required=True)
    fake = commands.add_parser('fake')
    fake.add_argument('--count', type=int, default=10)
    fake.add_argument('--seed', type=int)
    fake.add_argument('--order-date')
    fake.add_argument('--customers-only',action='store_true')
    fake.add_argument('--state-code')
    fake.add_argument('--country-code',default='US')
    sale = commands.add_parser('sale')
    sale.add_argument('--customer-id',type=int,required=True)
    sale.add_argument('--product-id',type=int,required=True)
    sale.add_argument('--order-date',required=True)
    sale.add_argument('--quantity',type=int,default=1)
    sale.add_argument('--unit-price')
    sale.add_argument('--discount',default='0',help='Fraction from 0 to 1')
    move = commands.add_parser('move')
    move.add_argument('--customer-id',type=int,required=True)
    move.add_argument('--effective-date',required=True)
    move.add_argument('--state-code',required=True)
    move.add_argument('--country-code',default='US')
    move.add_argument('--city',required=True)
    move.add_argument('--address-line',required=True)
    move.add_argument('--postal-code',required=True)
    pricing = commands.add_parser('pricing')
    pricing.add_argument('--product-id',type=int,required=True)
    pricing.add_argument('--standard-cost',required=True)
    pricing.add_argument('--list-price',required=True)
    load = commands.add_parser('load')
    load.add_argument('--mode', choices=['full', 'partial'], default='partial')
    load.add_argument('--start-date')
    load.add_argument('--end-date')
    truncate = commands.add_parser('truncate')
    truncate.add_argument('--yes', action='store_true', help='Confirm emptying the star tables')
    reset=commands.add_parser('reset',help='Restore original AdventureWorks source schemas/data and clear the star')
    reset.add_argument('--yes',action='store_true',help='Confirm deletion of source changes and star data')
    args = parser.parse_args()
    common = dict(backend=args.backend, directory=args.directory)
    if args.command=='reset':
        if not args.yes:
            parser.error('reset requires --yes; it removes source changes and clears the star schema')
        result=reset_adventureworks(**common)
    elif args.command == 'fake':
        result = generate_fake_data(args.count, seed=args.seed, order_date=args.order_date,
                                   create_orders=not args.customers_only,state_code=args.state_code,
                                   country_code=args.country_code,**common)
    elif args.command == 'sale':
        result = make_customer_sale(args.customer_id,args.product_id,order_date=args.order_date,
                                   quantity=args.quantity,unit_price=args.unit_price,discount=args.discount,**common)
    elif args.command == 'move':
        result = change_customer_address(args.customer_id,effective_date=args.effective_date,
                                         state_code=args.state_code,country_code=args.country_code,
                                         city=args.city,address_line=args.address_line,postal_code=args.postal_code,**common)
    elif args.command == 'pricing':
        result = update_product_pricing(args.product_id,standard_cost=args.standard_cost,list_price=args.list_price,**common)
    elif args.command == 'load':
        result = load_star(args.mode, start_date=args.start_date, end_date=args.end_date, **common)
    elif args.yes:
        result = truncate_star(**common)
    else:
        parser.error('truncate requires --yes')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
