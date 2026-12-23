import asyncio

from demos import (
    demo_day1,
    demo_day2,
    demo_day3,
    demo_day4,
    demo_day5,
    demo_day6,
)


async def main() -> None:
    """
    ======================================
             Asynchronous Web Crawler
    ======================================
    """

    await demo_day1()
    await demo_day2()
    await demo_day3()
    await demo_day4()
    await demo_day5()
    await demo_day6()


if __name__ == "__main__":
    asyncio.run(main())
