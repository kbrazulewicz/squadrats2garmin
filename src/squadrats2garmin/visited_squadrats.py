import argparse
import logging
import sys
import tempfile
from pathlib import Path

from squadrats2garmin.common.mkgmap import VisitedSquadratsConfig
from squadrats2garmin.common.osm import OSMProducer
from squadrats2garmin.common.timer import timeit
from squadrats2garmin.common.visited import GeoJSONOSMProducer, SquadratsTrophiesProvider, SquadratsGeoJsonProvider

logger = logging.getLogger(__name__)


def parse_args():
    parser = argparse.ArgumentParser(description="Convert Squadrats' 'visited squadrats' to Garmin IMG map")

    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('-u', '--user-id', help="Squadrats' user id")
    action.add_argument('-g', '--geojson', type=Path, help="Squadrats' 'visited squadrats' GeoJSON")

    parser.add_argument('-v', '--verbose', action='store_true', help="verbose output")
    parser.add_argument('--keep', action='store_true', help="keep output files after processing")
    parser.add_argument('-o', '--output', required=True, help="output file")

    return parser.parse_args()


def generate_osm(output: Path, args):
    osm_producer: OSMProducer

    if args.user_id:
        osm_producer = GeoJSONOSMProducer(provider=SquadratsTrophiesProvider(user_id=args.user_id))
    elif args.geojson:
        osm_producer = GeoJSONOSMProducer(provider=SquadratsGeoJsonProvider(source=args.geojson))
    else:
        raise ValueError

    osm_producer.to_file(output)


def visited_squadrats():
    args = parse_args()

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO)

    with tempfile.TemporaryDirectory(prefix="mkgmap-", delete=(not args.keep)) as tmp_dir_name:
        tmp_dir = Path(tmp_dir_name)
        osm_path = tmp_dir / 'squadrats-visited.osm'

        generate_osm(output=osm_path, args=args)

        config = VisitedSquadratsConfig(
            output=Path(args.output),
            config={
                'output_dir': tmp_dir
            },
            osm_path=osm_path
        )

        logger.info("Building Garmin IMG file %s", config.output)
        config.build_garmin_img()

        if args.keep:
            logger.info(f"Keeping output files in {tmp_dir_name}")


def main():
    with timeit(msg=f"{sys.argv}"):
        visited_squadrats()


if __name__ == "__main__":
    main()
