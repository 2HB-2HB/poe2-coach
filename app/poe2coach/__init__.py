"""POE2 Coach - personal Path of Exile 2 helper (Windows, Python + Tk).

Safety rules that every module follows:
  * never send keyboard/mouse input to the game,
  * never read or write game memory or network traffic,
  * read the screen only once per explicit hotkey press (OCR fallback),
  * network calls only when the user presses a button (exception: one update check on launch, can be
    turned off; downloads only after the user says yes).
"""
VERSION = '1.0.100'
APP_NAME = 'POE2 코치'
