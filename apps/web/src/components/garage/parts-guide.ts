/** What the garage says about each part. Facts are the published regulations' headline figures; see docs/3d-experience/DATA_SOURCES.md. */
export interface PartGuide {
  id: string;
  name: string;
  /** Model parts that light up. */
  parts: string[];
  /** The dot, in car coordinates (x forward, y up, z right; metres). */
  at: [number, number, number];
  /** Which way the dot faces, so dots on the far side fade out. */
  facing: [number, number, number];
  camera: [number, number, number];
  target: [number, number, number];
  /** How far the highlight reaches from the dot, metres; 1.1 unless set. */
  radius?: number;
  what: string;
  how: string;
  season: string;
}

export const PART_GUIDE: PartGuide[] = [
  {
    id: "front-wing", radius: 3, name: "Front wing", parts: ["front_wing"], at: [2.35, 0.27, 0.62], facing: [0.7, 0.7, 0.2], camera: [4.6, 1.15, 2.1], target: [2.2, 0.25, 0.1],
    what: "The first part of the car to meet the air. Its elements make front downforce and set up the flow for everything behind.",
    how: "More flap angle adds front grip and moves the balance forward. The end plates steer air round the front tyres, whose wake would otherwise spoil the floor.",
    season: "2022 to 2025 wings had up to four fixed elements. From 2026 the wing is narrower and its flaps move: closed in corners, flattened on the straights.",
  },
  {
    id: "nose", name: "Nose", parts: ["nose"], at: [2.0, 0.46, 0], facing: [0.4, 0.9, 0], camera: [4.2, 1.7, 1.2], target: [1.8, 0.35, 0],
    what: "Joins the front wing to the survival cell and is the front crash structure.",
    how: "It must absorb the energy of a frontal impact in the FIA crash test, so its shape is a compromise between strength, weight and airflow to the floor.",
    season: "The number is carried here so marshals and viewers can read it head on.",
  },
  {
    id: "front-suspension", radius: 9, name: "Front suspension", parts: ["suspension_front", "upright_fl", "upright_fr"], at: [1.35, 0.52, 0.52], facing: [0.2, 0.6, 0.8], camera: [2.7, 1.15, 2.5], target: [1.3, 0.38, 0.4],
    what: "Two wishbones locate each wheel; a push rod or pull rod works the springs and dampers inside the chassis.",
    how: "It controls ride height as downforce loads the car. Ground effect floors only work in a small window, so the platform is kept very stiff.",
    season: "Hydraulic suspension elements and inerters have been banned since 2022. Teams choose push rod or pull rod freely.",
  },
  {
    id: "brakes", radius: 9, name: "Brake ducts", parts: ["upright_fl", "upright_fr", "upright_rl", "upright_rr"], at: [1.31, 0.62, 0.7], facing: [0.3, 0.4, 0.9], camera: [2.5, 0.95, 2.6], target: [1.3, 0.38, 0.75],
    what: "Scoops that feed cooling air to carbon discs and calipers inside the wheel.",
    how: "Bigger ducts cool better but cost drag. Heat from the brakes also reaches the rim and changes tyre temperature and pressure.",
    season: "18 inch wheels came in 2022 with larger discs. At the rear, energy recovery does part of the braking, and much more of it from 2026.",
  },
  {
    id: "tyres", radius: 9, name: "Tyres", parts: ["wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr"], at: [1.32, 0.72, 0.86], facing: [0.2, 0.5, 0.9], camera: [2.9, 0.8, 3.1], target: [1.2, 0.36, 0.8],
    what: "Pirelli slicks in three dry compounds a weekend, plus intermediate and wet. The sidewall colour tells you which.",
    how: "Softer rubber grips sooner and wears faster. A dry race needs at least two different dry compounds, which is what makes strategy interesting.",
    season: "This model has the 2022 to 2025 sizes. The 2026 tyres are 25 mm narrower at the front and 30 mm at the rear.",
  },
  {
    id: "halo", name: "Halo", parts: ["halo"], at: [0.55, 0.9, 0], facing: [0.5, 0.8, 0], camera: [2.4, 1.75, 1.7], target: [0.15, 0.8, 0],
    what: "A titanium hoop round the driver's head, compulsory since 2018.",
    how: "It has to survive loads far above the car's own weight and deflects wheels, barriers and other cars from the cockpit.",
    season: "Teams may add a thin carbon fairing to tidy the airflow, which is the textured surface here.",
  },
  {
    id: "cockpit", radius: 1.2, name: "Cockpit", parts: ["cockpit", "driver", "steering_wheel"], at: [0.1, 0.92, 0.12], facing: [0, 1, 0.1], camera: [-0.9, 1.95, 0.7], target: [0.15, 0.72, 0],
    what: "The driver sits low with raised feet inside the carbon survival cell. The steering wheel carries the display and most controls.",
    how: "Gear changes, brake balance, differential and energy modes are all set by hand from the wheel during the lap.",
    season: "The headrest foam and the padding round the helmet are part of the safety cell and lift out so the driver can leave quickly.",
  },
  {
    id: "sidepods", radius: 0.95, name: "Sidepods", parts: ["sidepods"], at: [-0.25, 0.6, 0.66], facing: [0.1, 0.4, 0.9], camera: [1.6, 1.3, 3.4], target: [-0.4, 0.45, 0.3],
    what: "House the radiators and the side impact structures.",
    how: "Air goes in at the front to cool the power unit. The undercut below keeps energetic air running to the back of the floor.",
    season: "The deep undercut and sloping top seen here are typical of ground effect cars.",
  },
  {
    id: "air-intake", radius: 0.75, name: "Air intake", parts: ["engine_cover"], at: [-0.5, 1.05, 0], facing: [0.7, 0.7, 0], camera: [1.4, 1.9, 1.6], target: [-0.7, 0.85, 0],
    what: "The airbox above the driver's head feeds the turbocharger and some of the cooling.",
    how: "It sits in clean air. The roll structure behind it carries the car's weight if it lands upside down.",
    season: "The T-shaped mount on top holds the main television camera, whose view the onboard camera in replays imitates.",
  },
  {
    id: "power-unit", radius: 9, name: "Power unit", parts: ["pu_ice", "pu_turbo", "pu_mgu_h", "pu_mgu_k", "pu_battery", "pu_gearbox"], at: [-1.3, 0.72, 0.2], facing: [-0.1, 0.8, 0.5], camera: [-2.6, 1.9, 2.6], target: [-1.1, 0.45, 0],
    what: "A 1.6 litre turbocharged V6 with electric motors and a battery. The engine is a stressed part of the car: the gearbox and rear suspension bolt to it.",
    how: "The battery stores energy recovered under braking and gives it back on the straights. Here the bodywork is ghosted to show where each part sits.",
    season: "To 2025 there were two motor generators, one on the crankshaft (MGU-K) and one on the turbo (MGU-H). From 2026 the MGU-H is gone and the MGU-K does nearly three times the work.",
  },
  {
    id: "floor", radius: 2.6, name: "Floor", parts: ["floor"], at: [-0.7, 0.2, 0.76], facing: [0, 0.4, 0.9], camera: [0.2, 0.55, 3.4], target: [-0.7, 0.2, 0.3],
    what: "The biggest source of downforce on a ground effect car.",
    how: "Tunnels underneath squeeze the air so it speeds up and its pressure drops, which pulls the car down. The edges try to seal the sides.",
    season: "2022 to 2025 floors have long Venturi tunnels. From 2026 the floor is flatter, with a bigger diffuser and less reliance on running close to the ground.",
  },
  {
    id: "rear-suspension", radius: 3, name: "Rear suspension", parts: ["suspension_rear", "upright_rl", "upright_rr"], at: [-2.2, 0.55, 0.45], facing: [-0.3, 0.6, 0.7], camera: [-3.9, 1.25, 2.2], target: [-2.1, 0.38, 0.2],
    what: "Carries the driven wheels and mounts to the gearbox casing.",
    how: "Its arms also sit in the air feeding the beam wing and diffuser, so they are shaped and angled for flow as well as load.",
    season: "The driveshaft runs inside one of the fairings.",
  },
  {
    id: "diffuser", name: "Diffuser", parts: ["floor", "rear_structure"], at: [-2.55, 0.3, 0.3], facing: [-0.9, 0.2, 0.2], camera: [-5.0, 0.75, 1.3], target: [-2.4, 0.3, 0],
    what: "The rising exit of the floor.",
    how: "It lets the fast air under the car slow down and expand gently. The harder it can work without the flow separating, the more the whole floor sucks.",
    season: "The red light above it must be on in the wet. It also flashes when the car is harvesting energy, to warn drivers behind.",
  },
  {
    id: "rear-wing", radius: 2, name: "Rear wing", parts: ["rear_wing", "rear_flap"], at: [-2.75, 1.05, 0.35], facing: [-0.4, 0.8, 0.3], camera: [-4.8, 1.7, 2.2], target: [-2.6, 0.8, 0],
    what: "Balances the front wing with rear downforce, at the price of drag.",
    how: "Opening the flap cuts drag on the straights. Use the flap control to move it.",
    season: "2022 to 2025: DRS, only within a second of the car ahead and only in marked zones. From 2026 every car opens its front and rear wings on set straights each lap, and the overtaking aid is extra electric power.",
  },
];
