import asyncio
import sys

if len(sys.argv) > 1 and sys.argv[1] == "login":
    from .browser import interactive_login

    asyncio.run(interactive_login())
else:
    from .server import main

    main()
