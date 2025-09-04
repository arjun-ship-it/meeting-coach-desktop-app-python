from setuptools import setup

setup(
    name="Meeting Coach",
    version="1.0",
    description="Meeting Recording Application",
    author="Your Name",
    packages=["meeting_coach"],
    install_requires=[
        'customtkinter>=5.2.0',
        'sounddevice>=0.4.6',
        'soundfile>=0.12.1',
        'numpy>=2.0.0',
        'psutil>=5.9.5',
        'pywin32>=307'
    ]
)
