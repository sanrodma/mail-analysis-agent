import os

if os.getenv("SPACE_ID"):
    from mail_analysis.hf_demo import build_demo

    demo = build_demo()
    demo.launch()
else:
    from mail_analysis.ui import main

    main()
