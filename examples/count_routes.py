#/usr/bin/env python

# Estimate an AS's route count from selected vantage-point RIBs for IPv4 or IPv6.

# Copyright 2025 Alarig Le Lay <alarig@swordarmor.fr>
# Code revised by Thomas Holterbach to support pulling data from bgproutes.io with the pybgproutesapi library.
# Distributed under the terms of the GNU General Public License v3

import argparse
import configparser
from datetime import datetime, UTC
import logging
import os
import sys

from pybgproutesapi import vantage_points, rib

argp = argparse.ArgumentParser(description=__doc__)
argp.add_argument(
    '-a', '--afi', metavar='str', default='ipv4',
    help='AFI in which we count the route (IPv4 or IPv6)'
)
argp.add_argument(
    '-c', '--config', metavar='str', default='count-as-cone-routes.ini',
    help='INI file to read the config from'
)
argp.add_argument(
    '-d', '--debug', action='count', default=0,
    help='debug logging to /tmp/count-as-cone-routes.log'
)

argp.add_argument('asn', type=int)
args = argp.parse_args()
if (args.debug):
    logging.basicConfig(
        filename='/tmp/count-as-cone-routes.log',
        encoding='utf-8',
        format='%(asctime)s %(message)s',
        level=logging.DEBUG
    )

_log = logging.getLogger(os.path.basename(__file__))

config = configparser.ConfigParser()
config.read(args.config)

api_endpoint = config['bgproutes.io']['endpoint'].strip().rstrip('/')
api_base_url = api_endpoint if '://' in api_endpoint else f'https://{api_endpoint}'
api_key = config['bgproutes.io']['key'].strip()

vantage_points_sources  = ('bgproutes.io', 'pch' , 'ris', 'routeviews', 'cgtf')
vantage_points_asns     = (701, 1299, 2914, 3257, 3320, 3356, 3491, 5511, 6453,
                            6461, 6762, 6830, 7018, 12956)
                            # basically all T1 that I can think of this late

def route_count(afi, asn, date=None):
    afi = afi.lower()
    if date is None:
        date = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S")

    if asn in vantage_points_asns:
        _log.info('We have a query about a T1, empty reply for now')
        return 0

    try:
        req_vantage_points = vantage_points(
            sources=vantage_points_sources,
            vp_asns=vantage_points_asns,
            data_afi=6 if '6' in afi else 4,
            date=date,
            base_url=api_base_url,
            api_key=api_key,
        )

    except Exception as e:
        _log.error(f'{api_base_url}/v1/vantage_points returned error: {e}')
        sys.exit(1)

    route_count = {}
    for vp in req_vantage_points:
        print (f'Processing VP: {vp}')
        try:
            
            response = rib(
                vp,
                date=date,
                aspath_regexp=rf'(^| ){asn}( |$)',
                return_count=True,
                data_afi=6 if '6' in afi else 4,
                base_url=api_base_url,
                api_key=api_key,
            )

            if str(vp.unique_id) in response[vp.peering_protocol]:
                route_count[vp] = response[vp.peering_protocol][str(vp.unique_id)]
            else:
                route_count[vp] = 0

        except Exception as e:
            _log.error(f'{api_base_url}/v1/rib for {vp} returned error: {e}')
            continue     

        if route_count[vp] == 0:
            _log.debug(f'{vp} does not see {asn}')

    for vp, nb in route_count.items():
        print (vp, nb)

    # TODO: to be moved elsewhere, that’s just to test the algorithm
    if not route_count:
        _log.warning('No route counts were returned by any vantage point')
        return 0

    max_route_count = max(route_count.values())
    if max_route_count < 10:
        max_route_count *= 2
        max_route_count += 10
        return round(max_route_count, -1)
    elif max_route_count < 100:
        max_route_count *= 2
        max_route_count += 10
        return round(max_route_count, -1)
    elif max_route_count < 1000:
        max_route_count *= 1.5
        max_route_count += 100
        return int(round(max_route_count, -2))
    elif max_route_count < 10000:
        max_route_count *= 1.2
        max_route_count += 1000
        return int(round(max_route_count, -3))
    else:
        max_route_count += 10000
        return round(max_route_count, -4)

print(route_count(args.afi, args.asn))
