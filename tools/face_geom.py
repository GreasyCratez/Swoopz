"""Swoopz face geometry, shared by the painter (face_paint.py) and the 3D bake (render_pedal.py). No dependencies.

Face units: 420 wide x 700 tall, origin top left, seen straight down. The layout follows the treadle-pedal family it
is modelled on (a long rocking treadle on the left, a narrow control column on the right); every part is our own.
Model space (Blender): inches, x to the right, y to the back (the toe end, top of the pedal), z up, origin under the
box's centre.
"""
FW, FH = 420, 700
PED_W = 4.2                          # inches across
PED_L = PED_W * FH / FW              # 7.0 long
PED_H = 1.55                         # box height
UNIT = PED_W / FW                    # inches per face unit (0.01)

# the treadle pocket and the treadle in it (face units: centre u, v; width, length)
TREADLE_C = (134, 352)
TREADLE_W, TREADLE_L = 188, 468
POCKET_PAD = 7                       # the pocket is this much bigger than the treadle on every side
AXLE_FRAC = 0.62                     # the axle sits this share of the length down from the toe
TILT_DEG = 16.0                      # heel-down is -TILT, toe-down is +TILT
TREADLE_T = 0.42                     # thickness, inches
TREADLE_TOP = PED_H + 0.04           # the flat treadle's top, inches

LADDER_X = 262                       # the pitch ladder, toe (top) to heel (bottom)
LADDER = [(LADDER_X, 112 + 22.5 * i) for i in range(13)]
LED_R = 6.6

MODE = (338, 160)                    # the big MODE knob
MIX = (300, 292)
TONE = (370, 292)
KNOB_R = {"Mode": 40, "Mix": 25, "Tone": 25}
KICK = (315, 440)                    # the KICK mini toggle
ENGAGE_LAMP = (350, 512)
FS = (350, 604)                      # the footswitch
SCREWS = [(25, 27), (395, 27), (25, 673), (395, 673)]
JACK_V = 250                         # the side jacks, face units from the top


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
