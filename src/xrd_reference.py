"""Lightweight XRD crystalline phase search-match database (400+ verified phases).

Combines the 34 curated laboratory catalyst/nanomaterial/mineral core standards,
16 common laboratory/polymer/pharmaceutical crystalline standards, and ~390 curated
ambient mineral phases derived from Crystallography Open Database (CC0 / AMCSD)
powder diffraction peak tables stored compactly in ``models/xrd_peaks_ref.json``
(< 1 MB on disk, < 5 MB RAM).
"""

from __future__ import annotations

from functools import lru_cache
import json
import math
from pathlib import Path
import re
from typing import Any

import numpy as np

from .utils import get_project_root

# Each phase: phase_id, phase_name, formula, crystal_system, category, reference_code,
# peaks: [[d_angstrom, rel_intensity_0_100, hkl], ...]
XRD_BUILTIN_PHASES: list[dict[str, Any]] = [{'phase_id': 'zno_wurtzite',
  'phase_name': 'ZnO (Wurtzite)',
  'formula': 'ZnO',
  'crystal_system': 'Hexagonal (P6₃mc)',
  'reference_code': 'ICDD 36-1451',
  'peaks': [[2.814, 57.0, '(100)'],
            [2.603, 44.0, '(002)'],
            [2.476, 100.0, '(101)'],
            [1.911, 23.0, '(102)'],
            [1.625, 32.0, '(110)'],
            [1.477, 27.0, '(103)'],
            [1.406, 4.0, '(200)'],
            [1.378, 21.0, '(112)'],
            [1.359, 12.0, '(201)']],
  'category': 'Oksit'},
 {'phase_id': 'tio2_anatase',
  'phase_name': 'TiO₂ (Anatase)',
  'formula': 'TiO₂',
  'crystal_system': 'Tetragonal (I4₁/amd)',
  'reference_code': 'ICDD 21-1272',
  'peaks': [[3.52, 100.0, '(101)'],
            [2.431, 8.0, '(103)'],
            [2.378, 20.0, '(004)'],
            [2.332, 10.0, '(112)'],
            [1.893, 35.0, '(200)'],
            [1.701, 20.0, '(105)'],
            [1.667, 20.0, '(211)'],
            [1.494, 6.0, '(213)'],
            [1.481, 14.0, '(204)'],
            [1.364, 6.0, '(116)']],
  'category': 'Oksit'},
 {'phase_id': 'tio2_rutile',
  'phase_name': 'TiO₂ (Rutile)',
  'formula': 'TiO₂',
  'crystal_system': 'Tetragonal (P4₂/mnm)',
  'reference_code': 'ICDD 21-1276',
  'peaks': [[3.247, 100.0, '(110)'],
            [2.487, 50.0, '(101)'],
            [2.3, 8.0, '(200)'],
            [2.188, 25.0, '(111)'],
            [2.054, 10.0, '(210)'],
            [1.688, 60.0, '(211)'],
            [1.624, 20.0, '(220)'],
            [1.48, 10.0, '(002)'],
            [1.36, 20.0, '(301)']],
  'category': 'Oksit'},
 {'phase_id': 'ag3po4_cubic',
  'phase_name': 'Ag₃PO₄ (Silver Phosphate)',
  'formula': 'Ag₃PO₄',
  'crystal_system': 'Cubic (P4̄3n)',
  'reference_code': 'ICDD 06-0505',
  'peaks': [[4.246, 18.0, '(110)'],
            [3.003, 100.0, '(200)'],
            [2.686, 20.0, '(210)'],
            [2.451, 45.0, '(211)'],
            [2.125, 8.0, '(220)'],
            [1.898, 12.0, '(310)'],
            [1.735, 10.0, '(222)'],
            [1.668, 12.0, '(320)'],
            [1.606, 15.0, '(321)']],
  'category': 'Fosfat / Arsenat'},
 {'phase_id': 'ag_fcc',
  'phase_name': 'Ag (Metallic Silver)',
  'formula': 'Ag',
  'crystal_system': 'Cubic (Fm3̄m)',
  'reference_code': 'ICDD 04-0783',
  'peaks': [[2.359, 100.0, '(111)'],
            [2.044, 40.0, '(200)'],
            [1.445, 25.0, '(220)'],
            [1.231, 26.0, '(311)'],
            [1.18, 12.0, '(222)'],
            [1.022, 4.0, '(400)']],
  'category': 'Metal / Element'},
 {'phase_id': 'ceo2_fluorite',
  'phase_name': 'CeO₂ (Cerianite / Fluorite)',
  'formula': 'CeO₂',
  'crystal_system': 'Cubic (Fm3̄m)',
  'reference_code': 'ICDD 34-0394',
  'peaks': [[3.124, 100.0, '(111)'],
            [2.706, 28.0, '(200)'],
            [1.913, 52.0, '(220)'],
            [1.632, 40.0, '(311)'],
            [1.562, 8.0, '(222)'],
            [1.353, 6.0, '(400)'],
            [1.241, 14.0, '(331)'],
            [1.21, 10.0, '(420)']],
  'category': 'Oksit'},
 {'phase_id': 'cuo_tenorite',
  'phase_name': 'CuO (Tenorite)',
  'formula': 'CuO',
  'crystal_system': 'Monoclinic (C2/c)',
  'reference_code': 'ICDD 48-1548',
  'peaks': [[2.753, 35.0, '(110)'],
            [2.524, 100.0, '(-111)'],
            [2.324, 96.0, '(111)'],
            [1.868, 25.0, '(-202)'],
            [1.711, 8.0, '(020)'],
            [1.582, 14.0, '(202)'],
            [1.506, 20.0, '(-113)'],
            [1.408, 15.0, '(-311)'],
            [1.376, 18.0, '(220)']],
  'category': 'Oksit'},
 {'phase_id': 'cu2o_cuprite',
  'phase_name': 'Cu₂O (Cuprite)',
  'formula': 'Cu₂O',
  'crystal_system': 'Cubic (Pn3̄m)',
  'reference_code': 'ICDD 05-0667',
  'peaks': [[3.02, 12.0, '(110)'],
            [2.465, 100.0, '(111)'],
            [2.135, 37.0, '(200)'],
            [1.743, 4.0, '(211)'],
            [1.51, 27.0, '(220)'],
            [1.287, 17.0, '(311)'],
            [1.233, 4.0, '(222)']],
  'category': 'Oksit'},
 {'phase_id': 'cu_fcc',
  'phase_name': 'Cu (Metallic Copper)',
  'formula': 'Cu',
  'crystal_system': 'Cubic (Fm3̄m)',
  'reference_code': 'ICDD 04-0836',
  'peaks': [[2.088, 100.0, '(111)'],
            [1.808, 46.0, '(200)'],
            [1.278, 20.0, '(220)'],
            [1.09, 17.0, '(311)'],
            [1.044, 5.0, '(222)']],
  'category': 'Metal / Element'},
 {'phase_id': 'fe3o4_magnetite',
  'phase_name': 'Fe₃O₄ (Magnetite)',
  'formula': 'Fe₃O₄',
  'crystal_system': 'Cubic Spinel (Fd3̄m)',
  'reference_code': 'ICDD 19-0629',
  'peaks': [[4.846, 8.0, '(111)'],
            [2.966, 30.0, '(220)'],
            [2.532, 100.0, '(311)'],
            [2.424, 8.0, '(222)'],
            [2.098, 20.0, '(400)'],
            [1.714, 12.0, '(422)'],
            [1.615, 30.0, '(511)'],
            [1.484, 40.0, '(440)'],
            [1.28, 10.0, '(533)']],
  'category': 'Oksit'},
 {'phase_id': 'fe2o3_hematite',
  'phase_name': 'α-Fe₂O₃ (Hematite)',
  'formula': 'α-Fe₂O₃',
  'crystal_system': 'Trigonal (R3̄c)',
  'reference_code': 'ICDD 33-0664',
  'peaks': [[3.684, 30.0, '(012)'],
            [2.7, 100.0, '(104)'],
            [2.519, 70.0, '(110)'],
            [2.207, 20.0, '(113)'],
            [1.841, 40.0, '(024)'],
            [1.694, 45.0, '(116)'],
            [1.599, 15.0, '(122)'],
            [1.485, 30.0, '(214)'],
            [1.453, 30.0, '(300)']],
  'category': 'Oksit'},
 {'phase_id': 'feooh_goethite',
  'phase_name': 'α-FeO(OH) (Goethite)',
  'formula': 'α-FeOOH',
  'crystal_system': 'Orthorhombic (Pnma)',
  'reference_code': 'RRUFF / ICDD 29-0713',
  'peaks': [[4.98, 12.0, '(020)'],
            [4.18, 100.0, '(110)'],
            [2.69, 35.0, '(130)'],
            [2.58, 12.0, '(021)'],
            [2.452, 50.0, '(111)'],
            [2.19, 20.0, '(140)'],
            [1.721, 20.0, '(221)'],
            [1.564, 15.0, '(151)']],
  'category': 'Hidroksit / Hidrat'},
 {'phase_id': 'sio2_quartz',
  'phase_name': 'α-SiO₂ (Quartz)',
  'formula': 'SiO₂',
  'crystal_system': 'Trigonal (P3₂21)',
  'reference_code': 'ICDD 46-1045',
  'peaks': [[4.257, 22.0, '(100)'],
            [3.343, 100.0, '(101)'],
            [2.457, 8.0, '(110)'],
            [2.282, 8.0, '(102)'],
            [2.237, 4.0, '(111)'],
            [2.128, 6.0, '(200)'],
            [1.818, 14.0, '(112)'],
            [1.672, 4.0, '(202)'],
            [1.541, 12.0, '(211)'],
            [1.375, 11.0, '(203)']],
  'category': 'Silikat'},
 {'phase_id': 'caco3_calcite',
  'phase_name': 'CaCO₃ (Calcite)',
  'formula': 'CaCO₃',
  'crystal_system': 'Trigonal (R3̄c)',
  'reference_code': 'ICDD 05-0586',
  'peaks': [[3.86, 12.0, '(012)'],
            [3.035, 100.0, '(104)'],
            [2.845, 3.0, '(006)'],
            [2.495, 14.0, '(110)'],
            [2.285, 18.0, '(113)'],
            [2.095, 18.0, '(202)'],
            [1.913, 17.0, '(018)'],
            [1.875, 17.0, '(116)'],
            [1.604, 8.0, '(212)']],
  'category': 'Karbonat'},
 {'phase_id': 'caco3_aragonite',
  'phase_name': 'CaCO₃ (Aragonite)',
  'formula': 'CaCO₃',
  'crystal_system': 'Orthorhombic (Pmcn)',
  'reference_code': 'ICDD 41-1475',
  'peaks': [[3.396, 100.0, '(111)'],
            [3.274, 52.0, '(021)'],
            [2.871, 4.0, '(002)'],
            [2.7, 46.0, '(012)'],
            [2.481, 33.0, '(200)'],
            [2.372, 38.0, '(112)'],
            [2.341, 31.0, '(130)'],
            [2.188, 11.0, '(211)'],
            [1.976, 65.0, '(221)'],
            [1.877, 25.0, '(041)']],
  'category': 'Karbonat'},
 {'phase_id': 'camgco3_dolomite',
  'phase_name': 'CaMg(CO₃)₂ (Dolomite)',
  'formula': 'CaMg(CO₃)₂',
  'crystal_system': 'Trigonal (R3̄)',
  'reference_code': 'RRUFF / ICDD 36-0426',
  'peaks': [[3.694, 5.0, '(012)'],
            [2.886, 100.0, '(104)'],
            [2.67, 10.0, '(006)'],
            [2.539, 8.0, '(015)'],
            [2.405, 15.0, '(110)'],
            [2.193, 30.0, '(113)'],
            [2.015, 18.0, '(202)'],
            [1.786, 25.0, '(116)'],
            [1.704, 15.0, '(018)']],
  'category': 'Karbonat'},
 {'phase_id': 'baso4_barite',
  'phase_name': 'BaSO₄ (Barite)',
  'formula': 'BaSO₄',
  'crystal_system': 'Orthorhombic (Pnma)',
  'reference_code': 'ICDD 24-1035',
  'peaks': [[4.34, 30.0, '(011)'],
            [3.9, 50.0, '(111)'],
            [3.577, 30.0, '(002)'],
            [3.444, 95.0, '(210)'],
            [3.319, 70.0, '(102)'],
            [3.103, 100.0, '(211)'],
            [2.836, 50.0, '(112)'],
            [2.729, 45.0, '(020)'],
            [2.121, 80.0, '(122)']],
  'category': 'Sülfat'},
 {'phase_id': 'mgo_periclase',
  'phase_name': 'MgO (Periclase)',
  'formula': 'MgO',
  'crystal_system': 'Cubic (Fm3̄m)',
  'reference_code': 'ICDD 45-0946',
  'peaks': [[2.431, 10.0, '(111)'],
            [2.106, 100.0, '(200)'],
            [1.489, 52.0, '(220)'],
            [1.27, 5.0, '(311)'],
            [1.216, 12.0, '(222)']],
  'category': 'Oksit'},
 {'phase_id': 'al2o3_corundum',
  'phase_name': 'α-Al₂O₃ (Corundum / Alumina)',
  'formula': 'Al₂O₃',
  'crystal_system': 'Trigonal (R3̄c)',
  'reference_code': 'ICDD 46-1212',
  'peaks': [[3.479, 75.0, '(012)'],
            [2.551, 90.0, '(104)'],
            [2.379, 40.0, '(110)'],
            [2.085, 100.0, '(113)'],
            [1.74, 45.0, '(024)'],
            [1.601, 85.0, '(116)'],
            [1.404, 30.0, '(214)'],
            [1.374, 50.0, '(300)']],
  'category': 'Oksit'},
 {'phase_id': 'caso4_gypsum',
  'phase_name': 'CaSO₄·2H₂O (Gypsum)',
  'formula': 'CaSO₄·2H₂O',
  'crystal_system': 'Monoclinic (C2/c)',
  'reference_code': 'ICDD 33-0311',
  'peaks': [[7.56, 100.0, '(020)'],
            [4.28, 55.0, '(12-1)'],
            [3.79, 22.0, '(040)'],
            [3.06, 60.0, '(14-1)'],
            [2.873, 30.0, '(002)'],
            [2.685, 35.0, '(022)'],
            [2.216, 10.0, '(15-2)'],
            [2.086, 16.0, '(122)'],
            [1.898, 18.0, '(062)']],
  'category': 'Sülfat'},
 {'phase_id': 'caso4_anhydrite',
  'phase_name': 'CaSO₄ (Anhydrite)',
  'formula': 'CaSO₄',
  'crystal_system': 'Orthorhombic (Amma)',
  'reference_code': 'ICDD 37-1496',
  'peaks': [[3.873, 6.0, '(111)'],
            [3.499, 100.0, '(002)'],
            [2.849, 30.0, '(210)'],
            [2.328, 20.0, '(202)'],
            [2.209, 20.0, '(212)'],
            [2.086, 9.0, '(113)'],
            [1.869, 16.0, '(230)'],
            [1.75, 11.0, '(004)'],
            [1.648, 15.0, '(232)']],
  'category': 'Sülfat'},
 {'phase_id': 'hydroxyapatite',
  'phase_name': 'Ca₁₀(PO₄)₆(OH)₂ (Hydroxyapatite)',
  'formula': 'Ca₁₀(PO₄)₆(OH)₂',
  'crystal_system': 'Hexagonal (P6₃/m)',
  'reference_code': 'ICDD 09-0432',
  'peaks': [[3.44, 40.0, '(002)'],
            [3.17, 12.0, '(102)'],
            [3.08, 18.0, '(210)'],
            [2.814, 100.0, '(211)'],
            [2.778, 60.0, '(112)'],
            [2.72, 60.0, '(300)'],
            [2.631, 25.0, '(202)'],
            [2.262, 20.0, '(310)'],
            [1.943, 30.0, '(222)'],
            [1.841, 40.0, '(213)']],
  'category': 'Fosfat / Arsenat'},
 {'phase_id': 'nacl_halite',
  'phase_name': 'NaCl (Halite)',
  'formula': 'NaCl',
  'crystal_system': 'Cubic (Fm3̄m)',
  'reference_code': 'ICDD 05-0628',
  'peaks': [[3.258, 13.0, '(111)'],
            [2.821, 100.0, '(200)'],
            [1.994, 55.0, '(220)'],
            [1.701, 2.0, '(311)'],
            [1.628, 15.0, '(222)'],
            [1.41, 6.0, '(400)'],
            [1.261, 11.0, '(420)']],
  'category': 'Halojenür'},
 {'phase_id': 'kcl_sylvite',
  'phase_name': 'KCl (Sylvite)',
  'formula': 'KCl',
  'crystal_system': 'Cubic (Fm3̄m)',
  'reference_code': 'ICDD 41-1476',
  'peaks': [[3.146, 100.0, '(200)'],
            [2.224, 59.0, '(220)'],
            [1.816, 23.0, '(222)'],
            [1.573, 8.0, '(400)'],
            [1.407, 20.0, '(420)'],
            [1.284, 13.0, '(422)']],
  'category': 'Halojenür'},
 {'phase_id': 'mgoh2_brucite',
  'phase_name': 'Mg(OH)₂ (Brucite)',
  'formula': 'Mg(OH)₂',
  'crystal_system': 'Trigonal (P3̄m1)',
  'reference_code': 'ICDD 07-0239',
  'peaks': [[4.77, 90.0, '(001)'],
            [2.725, 6.0, '(100)'],
            [2.365, 100.0, '(101)'],
            [1.794, 56.0, '(102)'],
            [1.573, 36.0, '(110)'],
            [1.494, 18.0, '(111)'],
            [1.373, 16.0, '(103)']],
  'category': 'Hidroksit / Hidrat'},
 {'phase_id': 'caoh2_portlandite',
  'phase_name': 'Ca(OH)₂ (Portlandite)',
  'formula': 'Ca(OH)₂',
  'crystal_system': 'Trigonal (P3̄m1)',
  'reference_code': 'ICDD 04-0733',
  'peaks': [[4.908, 74.0, '(001)'],
            [3.112, 23.0, '(100)'],
            [2.628, 100.0, '(101)'],
            [1.927, 42.0, '(102)'],
            [1.796, 36.0, '(110)'],
            [1.687, 21.0, '(111)'],
            [1.484, 13.0, '(201)']],
  'category': 'Hidroksit / Hidrat'},
 {'phase_id': 'agcl_chlorargyrite',
  'phase_name': 'AgCl (Chlorargyrite)',
  'formula': 'AgCl',
  'crystal_system': 'Cubic (Fm3̄m)',
  'reference_code': 'ICDD 31-1238',
  'peaks': [[3.204, 49.0, '(111)'],
            [2.775, 100.0, '(200)'],
            [1.962, 50.0, '(220)'],
            [1.673, 16.0, '(311)'],
            [1.602, 15.0, '(222)'],
            [1.387, 7.0, '(400)'],
            [1.241, 13.0, '(420)']],
  'category': 'Halojenür'},
 {'phase_id': 'zns_sphalerite',
  'phase_name': 'ZnS (Sphalerite)',
  'formula': 'ZnS',
  'crystal_system': 'Cubic (F4̄3m)',
  'reference_code': 'ICDD 05-0566',
  'peaks': [[3.123, 100.0, '(111)'],
            [2.705, 10.0, '(200)'],
            [1.912, 51.0, '(220)'],
            [1.633, 30.0, '(311)'],
            [1.351, 6.0, '(400)'],
            [1.24, 10.0, '(331)']],
  'category': 'Sülfür'},
 {'phase_id': 'si_diamond',
  'phase_name': 'Si (Silicon Standard)',
  'formula': 'Si',
  'crystal_system': 'Cubic (Fd3̄m)',
  'reference_code': 'ICDD 27-1402',
  'peaks': [[3.135, 100.0, '(111)'],
            [1.92, 55.0, '(220)'],
            [1.637, 30.0, '(311)'],
            [1.358, 6.0, '(400)'],
            [1.246, 11.0, '(331)'],
            [1.108, 12.0, '(422)']],
  'category': 'Metal / Element'},
 {'phase_id': 'kaolinite',
  'phase_name': 'Kaolinite (Clay)',
  'formula': 'Al₂Si₂O₅(OH)₄',
  'crystal_system': 'Triclinic (C1)',
  'reference_code': 'RRUFF / ICDD 14-0164',
  'peaks': [[7.17, 100.0, '(001)'],
            [4.37, 60.0, '(020)'],
            [4.19, 45.0, '(-111)'],
            [3.58, 80.0, '(002)'],
            [2.56, 35.0, '(130)'],
            [2.49, 40.0, '(-131)'],
            [2.34, 45.0, '(003)'],
            [1.62, 20.0, '(312)'],
            [1.49, 35.0, '(060)']],
  'category': 'Silikat'},
 {'phase_id': 'talc_clay',
  'phase_name': 'Talc',
  'formula': 'Mg₃Si₄O₁₀(OH)₂',
  'crystal_system': 'Monoclinic (C2/c)',
  'reference_code': 'RRUFF / ICDD 13-0558',
  'peaks': [[9.35, 100.0, '(002)'],
            [4.59, 45.0, '(020)'],
            [3.12, 80.0, '(006)'],
            [2.597, 30.0, '(202)'],
            [2.48, 40.0, '(-132)'],
            [1.529, 40.0, '(060)']],
  'category': 'Silikat'},
 {'phase_id': 'graphite_2h',
  'phase_name': 'Graphite (2H)',
  'formula': 'C',
  'crystal_system': 'Hexagonal (P6₃/mmc)',
  'reference_code': 'ICDD 41-1487',
  'peaks': [[3.354, 100.0, '(002)'],
            [2.132, 6.0, '(100)'],
            [2.032, 16.0, '(101)'],
            [1.677, 10.0, '(004)'],
            [1.231, 6.0, '(110)'],
            [1.155, 8.0, '(112)']],
  'category': 'Karbon / Nitrür / MOF'},
 {'phase_id': 'g_c3n4',
  'phase_name': 'g-C₃N₄ (Graphitic Carbon Nitride)',
  'formula': 'C₃N₄',
  'crystal_system': 'Layered Hexagonal',
  'reference_code': 'Ref. Photocatalyst',
  'peaks': [[6.78, 22.0, '(100)'], [3.25, 100.0, '(002)']],
  'category': 'Karbon / Nitrür / MOF'},
 {'phase_id': 'pyrite_fes2',
  'phase_name': 'FeS₂ (Pyrite)',
  'formula': 'FeS₂',
  'crystal_system': 'Cubic (Pa3̄)',
  'reference_code': 'RRUFF / ICDD 42-1340',
  'peaks': [[3.128, 35.0, '(111)'],
            [2.709, 85.0, '(200)'],
            [2.423, 65.0, '(210)'],
            [2.212, 50.0, '(211)'],
            [1.916, 40.0, '(220)'],
            [1.633, 100.0, '(311)'],
            [1.565, 20.0, '(222)']],
  'category': 'Sülfür'}]

# Standard synthetic/semiconductor/polymer/pharma crystalline phases beyond minerals
EXTRA_STANDARD_PHASES: list[dict[str, Any]] = [{'phase_id': 'Ag2O_cubic',
  'phase_name': 'Ag₂O (Gümüş(I) Oksit)',
  'formula': 'Ag2O',
  'crystal_system': 'Cubic',
  'category': 'Oksit',
  'reference_code': 'ICDD 41-1104',
  'peaks': [[3.34, 12.0, '(110)'],
            [2.724, 100.0, '(111)'],
            [2.359, 40.0, '(200)'],
            [1.668, 24.0, '(220)'],
            [1.422, 20.0, '(311)']]},
 {'phase_id': 'TiO2_brookite',
  'phase_name': 'TiO₂ (Brokit)',
  'formula': 'TiO2',
  'crystal_system': 'Orthorhombic',
  'category': 'Oksit',
  'reference_code': 'COD-9004137 / ICDD 29-1360',
  'peaks': [[3.512, 100.0, '(120)'],
            [3.465, 80.0, '(111)'],
            [2.9, 90.0, '(121)'],
            [2.476, 25.0, '(012)'],
            [2.409, 18.0, '(201)'],
            [1.893, 30.0, '(231)'],
            [1.691, 20.0, '(241)'],
            [1.662, 30.0, '(320)']]},
 {'phase_id': 'Al2O3_gamma',
  'phase_name': 'γ-Al₂O₃ (Gama Alümina)',
  'formula': 'Al2O3',
  'crystal_system': 'Cubic',
  'category': 'Oksit',
  'reference_code': 'ICDD 10-0425',
  'peaks': [[4.56, 40.0, '(111)'],
            [2.8, 20.0, '(220)'],
            [2.39, 80.0, '(311)'],
            [2.28, 50.0, '(222)'],
            [1.977, 100.0, '(400)'],
            [1.52, 30.0, '(511)'],
            [1.395, 100.0, '(440)']]},
 {'phase_id': 'SnO2_cassiterite',
  'phase_name': 'SnO₂ (Kasiterit / Kalay(IV) Oksit)',
  'formula': 'SnO2',
  'crystal_system': 'Tetragonal',
  'category': 'Oksit',
  'reference_code': 'COD-9009082 / ICDD 41-1445',
  'peaks': [[3.347, 100.0, '(110)'],
            [2.6427, 75.0, '(101)'],
            [2.369, 21.0, '(200)'],
            [1.7641, 57.0, '(211)'],
            [1.675, 14.0, '(220)'],
            [1.4984, 11.0, '(310)'],
            [1.4392, 12.0, '(112)'],
            [1.415, 14.0, '(301)']]},
 {'phase_id': 'ZrO2_monoclinic',
  'phase_name': 'm-ZrO₂ (Baddeleyit / Monoklinik Zirkonya)',
  'formula': 'ZrO2',
  'crystal_system': 'Monoclinic',
  'category': 'Oksit',
  'reference_code': 'COD-9007485 / ICDD 37-1484',
  'peaks': [[3.694, 18.0, '(011)'],
            [3.165, 100.0, '(-111)'],
            [2.841, 68.0, '(111)'],
            [2.623, 22.0, '(002)'],
            [2.54, 14.0, '(200)'],
            [2.214, 14.0, '(-211)'],
            [1.847, 20.0, '(022)'],
            [1.818, 22.0, '(220)']]},
 {'phase_id': 'ZrO2_tetragonal',
  'phase_name': 't-ZrO₂ (Tetragonal Zirkonya)',
  'formula': 'ZrO2',
  'crystal_system': 'Tetragonal',
  'category': 'Oksit',
  'reference_code': 'ICDD 50-1089',
  'peaks': [[2.96, 100.0, '(101)'],
            [2.57, 14.0, '(002)'],
            [2.54, 18.0, '(110)'],
            [1.82, 28.0, '(112)'],
            [1.8, 25.0, '(200)'],
            [1.545, 22.0, '(211)']]},
 {'phase_id': 'SiO2_cristobalite',
  'phase_name': 'α-Kristobalit (SiO₂)',
  'formula': 'SiO2',
  'crystal_system': 'Tetragonal',
  'category': 'Silikat',
  'reference_code': 'COD-9001580 / ICDD 39-1425',
  'peaks': [[4.04, 100.0, '(101)'],
            [3.136, 12.0, '(111)'],
            [2.841, 14.0, '(102)'],
            [2.485, 20.0, '(200)'],
            [1.929, 5.0, '(212)']]},
 {'phase_id': 'Montmorillonite',
  'phase_name': 'Montmorillonit (Smektit Kili)',
  'formula': '(Na,Ca)0.33(Al,Mg)2(Si4O10)(OH)2·nH2O',
  'crystal_system': 'Monoclinic',
  'category': 'Silikat',
  'reference_code': 'ICDD 13-0135',
  'peaks': [[14.7, 100.0, '(001)'],
            [4.48, 60.0, '(110)'],
            [3.05, 20.0, '(005)'],
            [2.56, 35.0, '(20-1)'],
            [1.498, 35.0, '(060)']]},
 {'phase_id': 'Al_OH_3_gibbsite',
  'phase_name': 'Gibsit (Al(OH)₃)',
  'formula': 'Al(OH)3',
  'crystal_system': 'Monoclinic',
  'category': 'Hidroksit',
  'reference_code': 'COD-9008180 / ICDD 33-0018',
  'peaks': [[4.849, 100.0, '(002)'],
            [4.371, 40.0, '(110)'],
            [4.319, 20.0, '(200)'],
            [3.306, 12.0, '(112)'],
            [2.452, 25.0, '(021)'],
            [2.385, 30.0, '(31-1)']]},
 {'phase_id': 'MoS2_2H_molybdenite',
  'phase_name': '2H-MoS₂ (Molibdenit)',
  'formula': 'MoS2',
  'crystal_system': 'Hexagonal',
  'category': 'Sülfür',
  'reference_code': 'ICDD 37-1492',
  'peaks': [[6.15, 100.0, '(002)'],
            [2.737, 16.0, '(100)'],
            [2.277, 45.0, '(103)'],
            [1.83, 25.0, '(105)'],
            [1.581, 12.0, '(110)'],
            [1.538, 14.0, '(008)']]},
 {'phase_id': 'BiVO4_monoclinic',
  'phase_name': 'BiVO₄ (Monoklinik Klinobisvanit / Fotokatalizör)',
  'formula': 'BiVO4',
  'crystal_system': 'Monoclinic',
  'category': 'Oksit',
  'reference_code': 'ICDD 14-0688',
  'peaks': [[3.095, 100.0, '(-121)'],
            [3.081, 95.0, '(121)'],
            [4.75, 30.0, '(011)'],
            [4.67, 25.0, '(110)'],
            [2.922, 30.0, '(040)'],
            [2.546, 20.0, '(200)'],
            [1.928, 25.0, '(202)'],
            [1.718, 22.0, '(-161)']]},
 {'phase_id': 'BiOCl_bismoclite',
  'phase_name': 'BiOCl (Bizmut Oksiklorür / Fotokatalizör)',
  'formula': 'BiOCl',
  'crystal_system': 'Tetragonal',
  'category': 'Halojenür',
  'reference_code': 'ICDD 06-0249',
  'peaks': [[7.38, 40.0, '(001)'],
            [3.442, 95.0, '(101)'],
            [2.753, 100.0, '(110)'],
            [2.677, 90.0, '(102)'],
            [2.205, 30.0, '(112)'],
            [1.946, 35.0, '(200)'],
            [1.573, 25.0, '(212)']]},
 {'phase_id': 'WO3_monoclinic',
  'phase_name': 'WO₃ (Tungsten Trioksit)',
  'formula': 'WO3',
  'crystal_system': 'Monoclinic',
  'category': 'Oksit',
  'reference_code': 'ICDD 43-1035',
  'peaks': [[3.84, 95.0, '(002)'],
            [3.76, 90.0, '(020)'],
            [3.65, 100.0, '(200)'],
            [2.688, 60.0, '(022)'],
            [2.626, 65.0, '(202)'],
            [2.156, 30.0, '(222)'],
            [1.825, 35.0, '(400)']]},
 {'phase_id': 'BaTiO3_tetragonal',
  'phase_name': 'BaTiO₃ (Baryum Titanat, Tetragonal)',
  'formula': 'BaTiO3',
  'crystal_system': 'Tetragonal',
  'category': 'Oksit',
  'reference_code': 'ICDD 05-0626',
  'peaks': [[4.03, 12.0, '(001)'],
            [2.838, 100.0, '(110)'],
            [2.314, 46.0, '(111)'],
            [2.019, 12.0, '(002)'],
            [1.997, 37.0, '(200)'],
            [1.638, 35.0, '(211)'],
            [1.419, 18.0, '(220)']]},
 {'phase_id': 'SrTiO3_tausonite',
  'phase_name': 'SrTiO₃ (Stronsiyum Titanat Perovskit)',
  'formula': 'SrTiO3',
  'crystal_system': 'Cubic',
  'category': 'Oksit',
  'reference_code': 'COD-9002806 / ICDD 35-0734',
  'peaks': [[2.761, 100.0, '(110)'],
            [2.254, 30.0, '(111)'],
            [1.952, 50.0, '(200)'],
            [1.594, 40.0, '(211)'],
            [1.38, 25.0, '(220)'],
            [1.127, 15.0, '(222)']]},
 {'phase_id': 'NiO_bunsenite',
  'phase_name': 'NiO (Nikel(II) Oksit / Bunsenit)',
  'formula': 'NiO',
  'crystal_system': 'Cubic',
  'category': 'Oksit',
  'reference_code': 'COD-9008693 / ICDD 47-1049',
  'peaks': [[2.412, 61.0, '(111)'],
            [2.089, 100.0, '(200)'],
            [1.477, 35.0, '(220)'],
            [1.259, 13.0, '(311)'],
            [1.206, 8.0, '(222)']]},
 {'phase_id': 'Co3O4_spinel',
  'phase_name': 'Co₃O₄ (Kobalt(II,III) Oksit Spinel)',
  'formula': 'Co3O4',
  'crystal_system': 'Cubic',
  'category': 'Oksit',
  'reference_code': 'ICDD 42-1467',
  'peaks': [[4.669, 20.0, '(111)'],
            [2.86, 40.0, '(220)'],
            [2.438, 100.0, '(311)'],
            [2.021, 25.0, '(400)'],
            [1.555, 35.0, '(511)'],
            [1.429, 45.0, '(440)']]},
 {'phase_id': 'V2O5_shcherbinaite',
  'phase_name': 'V₂O₅ (Vanadyum Pentoksit)',
  'formula': 'V2O5',
  'crystal_system': 'Orthorhombic',
  'category': 'Oksit',
  'reference_code': 'ICDD 41-1426',
  'peaks': [[4.38, 100.0, '(001)'],
            [4.09, 35.0, '(101)'],
            [3.4, 90.0, '(110)'],
            [2.88, 65.0, '(301)'],
            [2.76, 35.0, '(011)'],
            [2.61, 40.0, '(111)'],
            [2.185, 25.0, '(002)']]},
 {'phase_id': 'ZIF8_MOF',
  'phase_name': 'ZIF-8 (Zeolitik İmidazolat Kafesi)',
  'formula': 'Zn(C4H5N2)2',
  'crystal_system': 'Cubic',
  'category': 'Karbon / Nitrür / MOF',
  'reference_code': 'CCDC 602542 / Literature',
  'peaks': [[12.01, 100.0, '(011)'],
            [8.49, 32.0, '(002)'],
            [6.93, 75.0, '(112)'],
            [5.99, 25.0, '(022)'],
            [5.37, 42.0, '(013)'],
            [4.9, 35.0, '(222)'],
            [3.62, 20.0, '(233)']]},
 {'phase_id': 'CdS_hawleyite',
  'phase_name': 'CdS (Kadmiyum Sülfür / Greenockit)',
  'formula': 'CdS',
  'crystal_system': 'Hexagonal',
  'category': 'Sülfür',
  'reference_code': 'COD-9008862 / ICDD 41-1049',
  'peaks': [[3.583, 62.0, '(100)'],
            [3.357, 59.0, '(002)'],
            [3.16, 100.0, '(101)'],
            [2.45, 25.0, '(102)'],
            [2.068, 57.0, '(110)'],
            [1.898, 42.0, '(103)'],
            [1.761, 45.0, '(112)']]},
 {'phase_id': 'PE_orthorhombic',
  'phase_name': 'Polietilen (HDPE/LDPE Yarı Kristal)',
  'formula': '(C2H4)n',
  'crystal_system': 'Orthorhombic',
  'category': 'Polimer',
  'reference_code': 'Polymer Standard (Bunn 1939)',
  'peaks': [[4.12, 100.0, '(110)'], [3.72, 45.0, '(200)'], [2.97, 10.0, '(210)'], [2.48, 12.0, '(020)']]},
 {'phase_id': 'PP_alpha',
  'phase_name': 'α-İzotaktik Polipropilen (PP)',
  'formula': '(C3H6)n',
  'crystal_system': 'Monoclinic',
  'category': 'Polimer',
  'reference_code': 'Polymer Standard (Natta)',
  'peaks': [[6.26, 100.0, '(110)'],
            [5.24, 82.0, '(040)'],
            [4.78, 75.0, '(130)'],
            [4.19, 55.0, '(111)'],
            [4.05, 60.0, '(13-1)'],
            [3.48, 25.0, '(060)']]},
 {'phase_id': 'Cellulose_Ibeta',
  'phase_name': 'Selüloz Iβ (Doğal Kristal Selüloz)',
  'formula': '(C6H10O5)n',
  'crystal_system': 'Monoclinic',
  'category': 'Polimer',
  'reference_code': 'Literature (Nishiyama)',
  'peaks': [[5.98, 35.0, '(1-10)'], [5.35, 45.0, '(110)'], [3.92, 100.0, '(200)'], [2.56, 18.0, '(004)']]},
 {'phase_id': 'Paracetamol_FormI',
  'phase_name': 'Parasetamol Form I (Monoklinik API)',
  'formula': 'C8H9NO2',
  'crystal_system': 'Monoclinic',
  'category': 'Farmasötik / Organik',
  'reference_code': 'CSD HXACAN01',
  'peaks': [[7.31, 60.0, '(001)'],
            [6.41, 45.0, '(110)'],
            [5.69, 70.0, '(20-1)'],
            [4.88, 50.0, '(200)'],
            [4.32, 85.0, '(11-1)'],
            [3.77, 100.0, '(20-2)'],
            [3.65, 65.0, '(002)'],
            [3.35, 55.0, '(21-2)']]},
 {'phase_id': 'LiFePO4_olivine',
  'phase_name': 'LiFePO₄ (Lityum Demir Fosfat / Katot)',
  'formula': 'LiFePO4',
  'crystal_system': 'Orthorhombic',
  'category': 'Fosfat / Arsenat',
  'reference_code': 'ICDD 81-1173 / COD-2100916',
  'peaks': [[5.17, 32.0, '(200)'], [4.27, 88.0, '(101)'], [3.92, 42.0, '(210)'], [3.48, 95.0, '(111)'], [3.01, 100.0, '(211)'], [2.78, 30.0, '(301)'], [2.52, 72.0, '(311)'], [2.27, 25.0, '(401)']]},
 {'phase_id': 'LiCoO2_layered',
  'phase_name': 'LiCoO₂ (Lityum Kobalt Oksit / Katot)',
  'formula': 'LiCoO2',
  'crystal_system': 'Trigonal',
  'category': 'Oksit',
  'reference_code': 'ICDD 50-0653',
  'peaks': [[4.68, 100.0, '(003)'], [2.40, 35.0, '(101)'], [2.34, 15.0, '(006)'], [2.00, 62.0, '(104)'], [1.56, 20.0, '(107)'], [1.43, 28.0, '(018)'], [1.40, 30.0, '(110)']]},
 {'phase_id': 'LiMn2O4_spinel',
  'phase_name': 'LiMn₂O₄ (Spinel Katot)',
  'formula': 'LiMn2O4',
  'crystal_system': 'Cubic',
  'category': 'Oksit',
  'reference_code': 'ICDD 35-0782',
  'peaks': [[4.76, 100.0, '(111)'], [2.48, 45.0, '(311)'], [2.38, 15.0, '(222)'], [2.06, 62.0, '(400)'], [1.68, 14.0, '(331)'], [1.58, 28.0, '(511)'], [1.46, 35.0, '(440)']]},
 {'phase_id': 'LaFeO3_perovskite',
  'phase_name': 'LaFeO₃ (Lantan Ferrit Perovskit)',
  'formula': 'LaFeO3',
  'crystal_system': 'Orthorhombic',
  'category': 'Oksit',
  'reference_code': 'ICDD 37-1493',
  'peaks': [[3.93, 38.0, '(101)'], [2.78, 100.0, '(121)'], [2.27, 25.0, '(220)'], [1.96, 35.0, '(202)'], [1.75, 16.0, '(240)'], [1.60, 30.0, '(242)'], [1.39, 18.0, '(400)']]},
 {'phase_id': 'BiFeO3_rhombo',
  'phase_name': 'BiFeO₃ (Bizmut Ferrit Multiferroik)',
  'formula': 'BiFeO3',
  'crystal_system': 'Trigonal',
  'category': 'Oksit',
  'reference_code': 'ICDD 71-2494',
  'peaks': [[3.96, 65.0, '(012)'], [2.81, 100.0, '(104)'], [2.78, 92.0, '(110)'], [2.28, 30.0, '(024)'], [1.98, 28.0, '(202)'], [1.76, 18.0, '(116)'], [1.62, 32.0, '(214)']]},
 {'phase_id': 'CoFe2O4_spinel',
  'phase_name': 'CoFe₂O₄ (Kobalt Ferrit Spinel)',
  'formula': 'CoFe2O4',
  'crystal_system': 'Cubic',
  'category': 'Oksit',
  'reference_code': 'ICDD 22-1086',
  'peaks': [[4.85, 14.0, '(111)'], [2.97, 34.0, '(220)'], [2.53, 100.0, '(311)'], [2.42, 10.0, '(222)'], [2.10, 24.0, '(400)'], [1.71, 14.0, '(422)'], [1.61, 32.0, '(511)'], [1.48, 42.0, '(440)']]},
 {'phase_id': 'NiFe2O4_spinel',
  'phase_name': 'NiFe₂O₄ (Nikel Ferrit Spinel)',
  'formula': 'NiFe2O4',
  'crystal_system': 'Cubic',
  'category': 'Oksit',
  'reference_code': 'ICDD 10-0325',
  'peaks': [[4.82, 16.0, '(111)'], [2.95, 32.0, '(220)'], [2.51, 100.0, '(311)'], [2.09, 24.0, '(400)'], [1.70, 12.0, '(422)'], [1.60, 30.0, '(511)'], [1.48, 40.0, '(440)']]},
 {'phase_id': 'ZnFe2O4_spinel',
  'phase_name': 'ZnFe₂O₄ (Çinko Ferrit Spinel)',
  'formula': 'ZnFe2O4',
  'crystal_system': 'Cubic',
  'category': 'Oksit',
  'reference_code': 'ICDD 22-1012',
  'peaks': [[4.88, 12.0, '(111)'], [2.99, 36.0, '(220)'], [2.55, 100.0, '(311)'], [2.11, 22.0, '(400)'], [1.72, 14.0, '(422)'], [1.63, 30.0, '(511)'], [1.49, 44.0, '(440)']]},
 {'phase_id': 'MgAl2O4_spinel',
  'phase_name': 'MgAl₂O₄ (Magnezyum Alüminat Spinel)',
  'formula': 'MgAl2O4',
  'crystal_system': 'Cubic',
  'category': 'Oksit',
  'reference_code': 'ICDD 21-1152',
  'peaks': [[4.67, 45.0, '(111)'], [2.86, 40.0, '(220)'], [2.44, 100.0, '(311)'], [2.02, 58.0, '(400)'], [1.56, 45.0, '(511)'], [1.43, 56.0, '(440)'], [1.23, 12.0, '(533)']]},
 {'phase_id': 'CuFe2O4_spinel',
  'phase_name': 'CuFe₂O₄ (Bakır Ferrit Spinel)',
  'formula': 'CuFe2O4',
  'crystal_system': 'Tetragonal',
  'category': 'Oksit',
  'reference_code': 'ICDD 34-0425',
  'peaks': [[4.86, 15.0, '(101)'], [2.96, 35.0, '(112)'], [2.52, 100.0, '(211)'], [2.42, 18.0, '(202)'], [2.09, 25.0, '(220)'], [1.61, 28.0, '(321)'], [1.48, 38.0, '(400)']]},
 {'phase_id': 'ZSM5_MFI',
  'phase_name': 'ZSM-5 (MFI Zeolit Katalizör)',
  'formula': 'NanAlnSi96-nO192',
  'crystal_system': 'Orthorhombic',
  'category': 'Silikat',
  'reference_code': 'IZA MFI / ICDD 44-0003',
  'peaks': [[11.18, 72.0, '(011)'], [10.02, 54.0, '(200)'], [9.75, 32.0, '(020)'], [3.85, 100.0, '(501)'], [3.82, 68.0, '(051)'], [3.72, 48.0, '(151)'], [3.65, 35.0, '(303)'], [3.00, 18.0, '(503)']]},
 {'phase_id': 'Zeolite_Y_FAU',
  'phase_name': 'Zeolit Y (FAU Faujasit)',
  'formula': 'Na56Al56Si136O384',
  'crystal_system': 'Cubic',
  'category': 'Silikat',
  'reference_code': 'IZA FAU / ICDD 39-1380',
  'peaks': [[14.29, 100.0, '(111)'], [8.75, 22.0, '(220)'], [7.46, 18.0, '(311)'], [5.68, 42.0, '(331)'], [4.38, 16.0, '(440)'], [3.77, 36.0, '(533)'], [3.31, 30.0, '(642)'], [2.86, 26.0, '(555)']]},
 {'phase_id': 'Zeolite_A_LTA',
  'phase_name': 'Zeolit A (LTA Moleküler Elek)',
  'formula': 'Na12Al12Si12O48',
  'crystal_system': 'Cubic',
  'category': 'Silikat',
  'reference_code': 'IZA LTA / ICDD 39-0222',
  'peaks': [[12.29, 100.0, '(200)'], [8.69, 68.0, '(220)'], [7.10, 50.0, '(222)'], [5.50, 26.0, '(420)'], [4.10, 48.0, '(600)'], [3.71, 65.0, '(622)'], [3.29, 52.0, '(642)'], [2.98, 62.0, '(820)']]},
 {'phase_id': 'SiC_beta_3C',
  'phase_name': 'β-SiC (3C Kübik Silisyum Karbür)',
  'formula': 'SiC',
  'crystal_system': 'Cubic',
  'category': 'Karbon / Nitrür / MOF',
  'reference_code': 'ICDD 29-1129',
  'peaks': [[2.52, 100.0, '(111)'], [2.18, 22.0, '(200)'], [1.54, 42.0, '(220)'], [1.31, 28.0, '(311)'], [1.26, 8.0, '(222)']]},
 {'phase_id': 'Si3N4_alpha',
  'phase_name': 'α-Si₃N₄ (Silisyum Nitrür Seramik)',
  'formula': 'Si3N4',
  'crystal_system': 'Trigonal',
  'category': 'Karbon / Nitrür / MOF',
  'reference_code': 'ICDD 41-0360',
  'peaks': [[4.31, 78.0, '(101)'], [3.88, 52.0, '(110)'], [3.37, 45.0, '(200)'], [2.89, 88.0, '(201)'], [2.59, 100.0, '(102)'], [2.54, 92.0, '(210)'], [2.32, 58.0, '(211)'], [2.08, 42.0, '(301)']]},
 {'phase_id': 'AlN_wurtzite',
  'phase_name': 'AlN (Alüminyum Nitrür)',
  'formula': 'AlN',
  'crystal_system': 'Hexagonal',
  'category': 'Karbon / Nitrür / MOF',
  'reference_code': 'ICDD 25-1133',
  'peaks': [[2.70, 100.0, '(100)'], [2.49, 60.0, '(002)'], [2.37, 82.0, '(101)'], [1.83, 25.0, '(102)'], [1.56, 38.0, '(110)'], [1.41, 26.0, '(103)'], [1.32, 22.0, '(112)']]},
 {'phase_id': 'hBN_hex',
  'phase_name': 'h-BN (Hekzagonal Bor Nitrür)',
  'formula': 'BN',
  'crystal_system': 'Hexagonal',
  'category': 'Karbon / Nitrür / MOF',
  'reference_code': 'ICDD 34-0421',
  'peaks': [[3.33, 100.0, '(002)'], [2.17, 18.0, '(100)'], [2.06, 12.0, '(101)'], [1.82, 10.0, '(102)'], [1.67, 14.0, '(004)'], [1.25, 8.0, '(110)']]},
 {'phase_id': 'WC_hex',
  'phase_name': 'WC (Tungsten Karbür)',
  'formula': 'WC',
  'crystal_system': 'Hexagonal',
  'category': 'Karbon / Nitrür / MOF',
  'reference_code': 'ICDD 51-0939',
  'peaks': [[2.84, 48.0, '(001)'], [2.52, 100.0, '(100)'], [1.88, 92.0, '(101)'], [1.45, 22.0, '(110)'], [1.29, 25.0, '(111)'], [1.26, 16.0, '(200)'], [1.15, 18.0, '(201)']]},
 {'phase_id': 'TiN_cubic',
  'phase_name': 'TiN (Titanyum Nitrür)',
  'formula': 'TiN',
  'crystal_system': 'Cubic',
  'category': 'Karbon / Nitrür / MOF',
  'reference_code': 'ICDD 38-1420',
  'peaks': [[2.45, 72.0, '(111)'], [2.12, 100.0, '(200)'], [1.50, 50.0, '(220)'], [1.28, 28.0, '(311)'], [1.22, 14.0, '(222)']]},
 {'phase_id': 'TiC_cubic',
  'phase_name': 'TiC (Titanyum Karbür)',
  'formula': 'TiC',
  'crystal_system': 'Cubic',
  'category': 'Karbon / Nitrür / MOF',
  'reference_code': 'ICDD 32-1383',
  'peaks': [[2.50, 78.0, '(111)'], [2.16, 100.0, '(200)'], [1.53, 52.0, '(220)'], [1.30, 30.0, '(311)'], [1.25, 16.0, '(222)']]},
 {'phase_id': 'WS2_2H',
  'phase_name': '2H-WS₂ (Tungsten Disülfür)',
  'formula': 'WS2',
  'crystal_system': 'Hexagonal',
  'category': 'Sülfür',
  'reference_code': 'ICDD 08-0237',
  'peaks': [[6.18, 100.0, '(002)'], [3.09, 24.0, '(004)'], [2.73, 42.0, '(100)'], [2.67, 50.0, '(101)'], [2.28, 52.0, '(103)'], [1.83, 30.0, '(105)'], [1.58, 25.0, '(110)']]},
 {'phase_id': 'PbS_galena',
  'phase_name': 'PbS (Galen / Kurşun Sülfür)',
  'formula': 'PbS',
  'crystal_system': 'Cubic',
  'category': 'Sülfür',
  'reference_code': 'ICDD 05-0592',
  'peaks': [[3.43, 84.0, '(111)'], [2.97, 100.0, '(200)'], [2.10, 57.0, '(220)'], [1.79, 35.0, '(311)'], [1.71, 16.0, '(222)'], [1.33, 18.0, '(420)']]},
 {'phase_id': 'AgBr_bromyrite',
  'phase_name': 'AgBr (Gümüş Bromür / Bromirit)',
  'formula': 'AgBr',
  'crystal_system': 'Cubic',
  'category': 'Halojenür',
  'reference_code': 'ICDD 06-0438',
  'peaks': [[2.89, 100.0, '(200)'], [2.04, 62.0, '(220)'], [1.67, 18.0, '(222)'], [1.29, 16.0, '(420)'], [1.18, 12.0, '(422)']]},
 {'phase_id': 'AgI_beta',
  'phase_name': 'β-AgI (Gümüş İyodür)',
  'formula': 'AgI',
  'crystal_system': 'Hexagonal',
  'category': 'Halojenür',
  'reference_code': 'ICDD 09-0374',
  'peaks': [[3.98, 60.0, '(100)'], [3.75, 100.0, '(002)'], [3.51, 30.0, '(101)'], [2.73, 22.0, '(102)'], [2.30, 82.0, '(110)'], [1.96, 52.0, '(112)']]},
 {'phase_id': 'Na2CO3_natrite',
  'phase_name': 'Na₂CO₃ (Sodyum Karbonat)',
  'formula': 'Na2CO3',
  'crystal_system': 'Monoclinic',
  'category': 'Karbonat',
  'reference_code': 'ICDD 37-0451',
  'peaks': [[3.44, 24.0, '(002)'], [2.96, 100.0, '(112)'], [2.71, 60.0, '(11-2)'], [2.55, 56.0, '(310)'], [2.36, 58.0, '(112)'], [2.18, 32.0, '(400)'], [1.89, 28.0, '(31-2)']]},
 {'phase_id': 'NaHCO3_nahcolite',
  'phase_name': 'NaHCO₃ (Sodyum Bikarbonat / Nahkolit)',
  'formula': 'NaHCO3',
  'crystal_system': 'Monoclinic',
  'category': 'Karbonat',
  'reference_code': 'ICDD 15-0700',
  'peaks': [[4.06, 20.0, '(110)'], [2.97, 100.0, '(111)'], [2.60, 85.0, '(012)'], [2.42, 22.0, '(131)'], [2.21, 30.0, '(12-2)'], [2.04, 28.0, '(141)'], [1.91, 20.0, '(210)']]},
 {'phase_id': 'NH4Cl_salammoniac',
  'phase_name': 'NH₄Cl (Amonyum Klorür)',
  'formula': 'NH4Cl',
  'crystal_system': 'Cubic',
  'category': 'Halojenür',
  'reference_code': 'ICDD 07-0007',
  'peaks': [[3.87, 25.0, '(100)'], [2.74, 100.0, '(110)'], [2.24, 12.0, '(111)'], [1.94, 16.0, '(200)'], [1.58, 22.0, '(211)'], [1.37, 10.0, '(220)']]},
 {'phase_id': 'K2SO4_arcanite',
  'phase_name': 'K₂SO₄ (Potasyum Sülfat / Arkanit)',
  'formula': 'K2SO4',
  'crystal_system': 'Orthorhombic',
  'category': 'Sülfat',
  'reference_code': 'ICDD 05-0613',
  'peaks': [[4.18, 30.0, '(021)'], [3.00, 100.0, '(130)'], [2.90, 92.0, '(112)'], [2.88, 65.0, '(200)'], [2.42, 30.0, '(041)'], [2.09, 32.0, '(222)'], [1.88, 22.0, '(042)']]},
 {'phase_id': 'Na2SO4_thenardite',
  'phase_name': 'Na₂SO₄ (Sodyum Sülfat / Tenardit)',
  'formula': 'Na2SO4',
  'crystal_system': 'Orthorhombic',
  'category': 'Sülfat',
  'reference_code': 'ICDD 37-1465',
  'peaks': [[4.66, 72.0, '(111)'], [3.84, 22.0, '(022)'], [3.18, 52.0, '(131)'], [3.08, 48.0, '(040)'], [2.78, 100.0, '(113)'], [2.64, 50.0, '(220)'], [1.86, 30.0, '(062)']]},
 {'phase_id': 'CuSO4_5H2O',
  'phase_name': 'CuSO₄·5H₂O (Bakır(II) Sülfat Pentahidrat)',
  'formula': 'CuSO4.5H2O',
  'crystal_system': 'Triclinic',
  'category': 'Sülfat',
  'reference_code': 'ICDD 11-0646',
  'peaks': [[5.48, 55.0, '(0-11)'], [4.73, 100.0, '(1-10)'], [3.99, 65.0, '(10-1)'], [3.71, 88.0, '(11-1)'], [3.30, 50.0, '(1-20)'], [3.05, 42.0, '(20-1)'], [2.75, 48.0, '(02-2)']]},
 {'phase_id': 'Fe_alpha_BCC',
  'phase_name': 'α-Fe (Metalik Demir, BCC)',
  'formula': 'Fe',
  'crystal_system': 'Cubic',
  'category': 'Metal / Element',
  'reference_code': 'ICDD 06-0696',
  'peaks': [[2.03, 100.0, '(110)'], [1.43, 20.0, '(200)'], [1.17, 30.0, '(211)'], [1.01, 10.0, '(220)']]},
 {'phase_id': 'Al_FCC',
  'phase_name': 'Al (Metalik Alüminyum, FCC)',
  'formula': 'Al',
  'crystal_system': 'Cubic',
  'category': 'Metal / Element',
  'reference_code': 'ICDD 04-0787',
  'peaks': [[2.34, 100.0, '(111)'], [2.02, 47.0, '(200)'], [1.43, 22.0, '(220)'], [1.22, 24.0, '(311)'], [1.17, 7.0, '(222)']]},
 {'phase_id': 'Ni_FCC',
  'phase_name': 'Ni (Metalik Nikel, FCC)',
  'formula': 'Ni',
  'crystal_system': 'Cubic',
  'category': 'Metal / Element',
  'reference_code': 'ICDD 04-0850',
  'peaks': [[2.03, 100.0, '(111)'], [1.76, 42.0, '(200)'], [1.25, 21.0, '(220)'], [1.06, 20.0, '(311)']]},
 {'phase_id': 'Au_FCC',
  'phase_name': 'Au (Metalik Altın, FCC)',
  'formula': 'Au',
  'crystal_system': 'Cubic',
  'category': 'Metal / Element',
  'reference_code': 'ICDD 04-0784',
  'peaks': [[2.36, 100.0, '(111)'], [2.04, 52.0, '(200)'], [1.44, 32.0, '(220)'], [1.23, 36.0, '(311)'], [1.18, 12.0, '(222)']]},
 {'phase_id': 'Pt_FCC',
  'phase_name': 'Pt (Metalik Platin, FCC)',
  'formula': 'Pt',
  'crystal_system': 'Cubic',
  'category': 'Metal / Element',
  'reference_code': 'ICDD 04-0802',
  'peaks': [[2.27, 100.0, '(111)'], [1.96, 53.0, '(200)'], [1.39, 31.0, '(220)'], [1.18, 33.0, '(311)'], [1.13, 12.0, '(222)']]},
 {'phase_id': 'Pd_FCC',
  'phase_name': 'Pd (Metalik Paladyum, FCC)',
  'formula': 'Pd',
  'crystal_system': 'Cubic',
  'category': 'Metal / Element',
  'reference_code': 'ICDD 46-1043',
  'peaks': [[2.25, 100.0, '(111)'], [1.95, 60.0, '(200)'], [1.38, 42.0, '(220)'], [1.17, 55.0, '(311)'], [1.12, 15.0, '(222)']]},
 {'phase_id': 'LaAlO3_perovskite',
  'phase_name': 'LaAlO₃ (Lantan Alüminat Perovskit)',
  'formula': 'LaAlO3',
  'crystal_system': 'Trigonal',
  'category': 'Oksit',
  'reference_code': 'ICDD 31-0022',
  'peaks': [[3.79, 55.0, '(012)'], [2.68, 100.0, '(110)'], [2.19, 38.0, '(202)'], [1.90, 42.0, '(024)'], [1.70, 22.0, '(122)'], [1.55, 36.0, '(300)']]}]

# Common minerals priority keywords (sourced from COD/AMCSD open catalog)
_PRIORITY_MINERALS: tuple[str, ...] = (
    "actinolite", "albite", "almandine", "alunite", "analcime", "andalusite",
    "anglesite", "anhydrite", "ankerite", "annite", "anorthite", "antigorite",
    "aragonite", "arsenopyrite", "augite", "azurite", "barite", "baryte",
    "beryl", "biotite", "boehmite", "borax", "bornite", "brookite",
    "brucite", "calcite", "cassiterite", "celestine", "cerussite", "chabazite",
    "chalcocite", "chalcopyrite", "chlorite", "chromite", "chrysotile", "cinnabar",
    "clinochlore", "clinoptilolite", "clinozoisite", "coesite", "colemanite", "copper",
    "cordierite", "corundum", "covellite", "cristobalite", "crocoite", "cryolite",
    "cuprite", "diamond", "diaspore", "dickite", "diopside", "dolomite",
    "enargite", "enstatite", "epidote", "epsomite", "eskolaite", "fayalite",
    "ferrihydrite", "fluorapatite", "fluorite", "forsterite", "galena", "gibbsite",
    "goethite", "gold", "graphite", "grossular", "gypsum", "halite",
    "halloysite", "hausmannite", "hedenbergite", "hematite", "heulandite", "hornblende",
    "hydrotalcite", "hydroxylapatite", "illite", "ilmenite", "iron", "jadeite",
    "jarosite", "kaolinite", "kieserite", "kyanite", "labradorite", "laumontite",
    "lepidocrocite", "leucite", "maghemite", "magnesite", "magnetite", "malachite",
    "manganite", "marcasite", "microcline", "mirabilite", "moissanite", "molybdenite",
    "monazite", "monetite", "montmorillonite", "muscovite", "natrojarosite", "natrolite",
    "nepheline", "nontronite", "olivine", "orpiment", "orthoclase", "pentlandite",
    "periclase", "perovskite", "phlogopite", "portlandite", "prehnite", "pyrite",
    "pyrolusite", "pyromorphite", "pyrope", "pyrophyllite", "pyrrhotite", "quartz",
    "realgar", "rhodochrosite", "rhodonite", "rutile", "sanidine", "saponite",
    "scheelite", "schorl", "serpentine", "siderite", "sillimanite", "silver",
    "smithsonite", "sodalite", "spessartine", "sphalerite", "spinel", "spodumene",
    "staurolite", "stibnite", "strontianite", "sulfur", "sylvite", "talc",
    "tennantite", "tenorite", "tetrahedrite", "titanite", "topaz", "tourmaline",
    "tremolite", "tridymite", "uraninite", "vermiculite", "vesuvianite", "vivianite",
    "willemite", "witherite", "wolframite", "wollastonite", "wurtzite", "zeolite",
    "zircon", "zoisite", "pyrite", "apatite", "spinel", "olivine", "garnet",
    "pyroxene", "feldspar", "plagioclase", "amphibole", "mica", "bauxite",
    "spodumene", "lepidolite", "bertrandite", "chrysoberyl", "phenakite", "rhodonite",
    "smithsonite", "hemimorphite", "hydrozincite", "cerargyrite", "anglesite",
    "vanadinite", "wulfenite", "mimetite", "turquoise", "variscite", "lazulite",
    "apophyllite", "stilbite", "thomsonite", "scolecite", "mesolite", "mordenite",
    "faujasite", "erionite", "phillipsite", "harmotome", "gismondine", "brewsterite",
    "anhydrite", "bassanite", "alunogen", "chalcanthite", "melanterite", "goslarite",
    "morenosite", "rozenite", "szomolnokite", "copiapite", "coquimbite", "polyhalite",
    "syngenite", "glauberite", "thenardite", "kainite", "langbeinite", "leonite",
    "picromerite", "aphthitalite", "carnallite", "bischofite", "tachyhydrite",
    "calomel", "atacamite", "paratacamite", "nantokite", "fluorite", "sellaite",
    "villiaumite", "bastnasite", "synchysite", "parisite", "monazite", "xenotime",
    "rutile", "ilmenite", "geikielite", "pyrophanite", "perovskite", "lueshite",
    "pyrochlore", "microlite", "columbite", "tantalite", "fergusonite", "euxenite",
    "samarskite", "cassiterite", "tapiolite", "stibiotantalite", "baddeleyite",
    "thorite", "coffinite", "autunite", "torbernite", "carnotite", "tyuyamunite",
    "bornite", "digenite", "chalcocite", "covellite", "djurleite", "anilite",
    "galena", "clausthalite", "altaite", "sphalerite", "wurtzite", "greenockite",
    "hawleyite", "metacinnabar", "cinnabar", "realgar", "orpiment", "stibnite",
    "bismuthinite", "pyrite", "marcasite", "cobaltite", "gersdorffite", "arsenopyrite",
    "loellingite", "skutterudite", "nickeline", "breithauptite", "millerite",
    "pentlandite", "pyrrhotite", "troilite", "mackinawite", "greigite", "cubanite",
    "stannite", "kesterite", "enargite", "famatinite", "pyrargyrite", "proustite",
    "stephanite", "polybasite", "acanthite", "argentite", "stromeyerite", "jalpaite",
    "hematite", "ilmenite", "corundum", "eskolaite", "karelianite", "bixbyite",
    "braunite", "hausmannite", "jacobsite", "franklinite", "chromite", "magnesiochromite",
    "hercynite", "gahnite", "galaxite", "ulvospinel", "trevorite", "magnesioferrite",
    "chrysoberyl", "bromellite", "zincite", "cuprite", "tenorite", "paramelaconite",
    "delafossite", "pyrolusite", "ramsdellite", "nsutite", "hollandite", "cryptomelane",
    "romanechite", "todorokite", "birnessite", "buserite", "goethite", "lepidocrocite",
    "akaganeite", "feroxyhyte", "diaspore", "boehmite", "gibbsite", "bayerite",
    "nordstrandite", "brucite", "portlandite", "pyrochroite", "theophrastite",
    "sassolite", "kernite", "tincalconite", "ulexite", "hydroboracite", "inyoite",
    "meyerhofferite", "inderite", "kurnakovite", "boracite", "datolite", "danburite",
    "axinite", "tourmaline", "dravite", "schorl", "elbaite", "liddicoatite",
    "stibiconite", "bindheimite", "valentinite", "senarmontite", "claudetite",
    "arsenolite", "bismite", "sillenite", "litharge", "massicot", "minium",
    "plattnerite", "scrutinyite", "tellurite", "paratellurite", "molybdite",
    "tungstite", "ferritungstite", "hydrotungstite", "calcite", "magnesite",
    "siderite", "rhodochrosite", "smithsonite", "otavite", "sphaerocobaltite",
    "gaspeite", "aragonite", "strontianite", "witherite", "cerussite", "dolomite",
    "ankerite", "kutnohorite", "minrecordite", "huntite", "norsethite", "barytocalcite",
    "alstonite", "benstonite", "shortite", "pirssonite", "gaylussite", "trona",
    "thermonatrite", "natron", "nahcolite", "dawsonite", "hydromagnesite", "nesquehonite",
    "lansfordite", "artinite", "hydrotalcite", "pyroaurite", "malachite", "azurite",
    "aurichalcite", "rosasite", "hydrozincite", "cerussite", "phosgenite", "bismutite",
    "soda niter", "nitratine", "niter", "nitrobarite", "barite", "celestine", "anglesite",
    "anhydrite", "gypsum", "bassanite", "epsomite", "hexahydrite", "goslarite",
    "chalcanthite", "alunite", "natroalunite", "jarosite", "natrojarosite", "plumbojarosite",
    "brochantite", "antlerite", "linarite", "caledonite", "cyanotrichite",
    "monazite", "xenotime", "apatite", "fluorapatite", "chlorapatite", "hydroxylapatite",
    "pyromorphite", "mimetite", "vanadinite", "brushite", "monetite", "newberyite",
    "struvite", "vivianite", "erythrite", "annabergite", "scorodite", "strengite",
    "variscite", "wavellite", "turquoise", "lazulite", "brazilianite", "amblygonite",
    "montebrasite", "triphylite", "lithiophilite", "heterosite", "purpurite",
    "wolframite", "ferberite", "huebnerite", "scheelite", "powellite", "wulfenite",
    "stolzite", "crocoite", "phoenicochroite", "descloizite", "mottramite", "carnotite",
)


def classify_mineral_category(name: str, formula: str) -> str:
    """Assign clean Turkish crystallographic/chemical category for XRD UI display."""
    txt = f"{name} {formula}"
    tl = txt.lower()
    f = formula.replace(" ", "")
    if any(k in tl for k in ("polymer", "polyethyl", "polyprop", "cellulose", "nylon", "ptfe")):
        return "Polimer"
    if any(k in tl for k in ("paracetamol", "aspirin", "ibuprofen", "caffeine", "lactose")):
        return "Farmasötik / Organik"
    if "graphite" in tl or "diamond" in tl or "zif" in tl or "nitride" in tl or "moissanite" in tl:
        return "Karbon / Nitrür / MOF"
    if re.search(r"Si\d*O|SiO|Si[0-9.]", f) and "O" in f:
        return "Silikat"
    if "silicate" in tl or any(k in tl for k in ("quartz", "kaolin", "zeolite", "feldspar", "mica", "olivine", "garnet", "pyroxene", "amphibole", "smectite", "albite", "orthoclase", "microcline", "talc", "muscovite", "biotite", "serpentine", "montmorillonite", "illite")):
        return "Silikat"
    if "CO3" in f or "C O3" in formula or "carbonate" in tl or any(k in tl for k in ("calcite", "aragonite", "dolomite", "ankerite", "magnesite", "siderite", "rhodochrosite", "smithsonite", "malachite", "azurite", "cerussite", "strontianite", "witherite")):
        return "Karbonat"
    if re.search(r"C\d*(?:\.\d+)?(?:Ca|Mg|Fe|Mn|Zn|Ba|Sr|Pb|Na|K|Cu).*O(?:3|6|9)", f) and "Si" not in f and "P" not in f and "S" not in f:
        return "Karbonat"
    if "SO4" in f or "S O4" in formula or "sulfate" in tl or any(k in tl for k in ("barite", "baryte", "gypsum", "anhydrite", "celestine", "anglesite", "alunite", "jarosite", "epsomite")):
        return "Sülfat"
    if any(tok in f for tok in ("PO4", "AsO4", "VO4", "HPO4")) or "phosphate" in tl or any(k in tl for k in ("apatite", "monazite", "xenotime", "vivianite", "turquoise", "vanadinite", "pyromorphite")):
        return "Fosfat / Arsenat"
    if any(tok in f for tok in ("BO3", "B2O", "B4O")) or "borate" in tl or any(k in tl for k in ("borax", "colemanite", "kernite", "ulexite")):
        return "Borat"
    if "NO3" in f or re.search(r"N(?:Na|K|Ba|Pb|Ag|Cu|NH4).*O3", f) or any(k in tl for k in ("nitratine", "niter", "nitrate")):
        return "Nitrat"
    if ("OH" in f or "(OH)" in f or "H2O" in f or re.search(r"(?:Al|Mg|Fe|Mn|Ca).*H\d*O\d", f)) and not any(k in f for k in ("SO4", "CO3", "PO4", "Si")):
        return "Hidroksit / Hidrat"
    if (re.search(r"S(?![a-z])", f) or "Se" in f or "Te" in f) and "O" not in f:
        return "Sülfür"
    if any(hal in f for hal in ("F", "Cl", "Br", "I")) and "O" not in f and "Si" not in f:
        return "Halojenür"
    if re.fullmatch(r"[A-Z][a-z]?(?:0?\.\d+|1)?", f) and "O" not in f:
        return "Metal / Element"
    if "O" in f:
        return "Oksit"
    return "Diğer İnorganik"


def _d_to_two_theta(d_angstrom: float, wavelength: float) -> float | None:
    if d_angstrom <= 0.0 or wavelength <= 0.0:
        return None
    sin_theta = wavelength / (2.0 * d_angstrom)
    if not (0.0 < sin_theta < 1.0):
        return None
    return float(2.0 * math.degrees(math.asin(sin_theta)))


def _two_theta_to_d(two_theta_deg: float, wavelength: float = 1.54184) -> float | None:
    if not (0.5 < two_theta_deg < 175.0) or wavelength <= 0.0:
        return None
    sin_t = math.sin(math.radians(0.5 * two_theta_deg))
    if sin_t <= 1e-6:
        return None
    return float(wavelength / (2.0 * sin_t))


def _format_formula_subscripts(raw_formula: str) -> str:
    """Compact formula whitespace cleanly (e.g. 'Ca C O3' -> 'CaCO3')."""
    cleaned = re.sub(r"\s+", "", str(raw_formula or "").strip())
    return cleaned


def build_expanded_xrd_library(
    cod_json_path: Path | None = None,
    target_total_phases: int = 1500,
) -> list[dict[str, Any]]:
    """Combine verified core + standard lab phases + curated COD/AMCSD mineral phases."""
    core_phases = list(XRD_BUILTIN_PHASES) + list(EXTRA_STANDARD_PHASES)
    seen_names: set[str] = set()
    for ph in core_phases:
        base_nm = re.sub(r"\([^)]*\)", "", str(ph["phase_name"])).strip().lower()
        seen_names.add(base_nm)
        # Also mark common short aliases
        for tok in re.split(r"[/,]+", str(ph["phase_name"]).lower()):
            cleaned = re.sub(r"[^a-z0-9]+", " ", tok).strip()
            if cleaned and len(cleaned) >= 4:
                seen_names.add(cleaned)

    cod_path = cod_json_path or (get_project_root() / "data" / "raw" / "open" / "xrd" / "cod_minerals_xrd.json")
    if not cod_path.exists():
        return core_phases

    raw_cod = json.loads(cod_path.read_text(encoding="utf-8"))
    entries = raw_cod.get("entries", [])
    if not isinstance(entries, list) or not entries:
        return core_phases

    # Group clean ambient COD entries by normalized mineral name
    by_mineral: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        name = str(entry.get("name", "")).strip()
        info = str(entry.get("info", "")).strip()
        peaks_raw = entry.get("peaks", [])
        if not name or not peaks_raw or len(peaks_raw) < 3:
            continue
        # Exclude non-ambient high-T / high-P crystallographic refinements
        if re.search(r"\b(\d+\s*K|GPa|kbar|MPa)\b", info, re.I):
            continue
        norm = re.sub(r"\s+", " ", name).strip().lower()
        if norm in seen_names or any(
            norm == s
            for s in (
                "quartz", "calcite", "anatase", "rutile", "brookite", "halite", "gypsum",
                "barite", "baryte", "hematite", "magnetite", "corundum", "kaolinite",
                "brucite", "gibbsite", "sylvite", "periclase", "aragonite", "graphite",
                "tenorite", "cuprite", "cassiterite", "baddeleyite", "hydroxylapatite",
                "bunsenite", "sphalerite", "zincite", "cerianite", "chlorargyrite",
                "tausonite", "molybdenite", "greenockite", "hawleyite", "silver", "pyrite", "dolomite", "anhydrite", "goethite", "portlandite", "talc",
            )
        ):
            continue
        by_mineral.setdefault(norm, []).append(entry)

    # Sort mineral names: priority minerals first, then well-known single-word minerals alphabetically
    priority_rank = {nm: idx for idx, nm in enumerate(_PRIORITY_MINERALS)}

    def _mineral_sort_key(nm: str) -> tuple[int, int, str]:
        if nm in priority_rank:
            return (0, priority_rank[nm], nm)
        is_simple = 0 if ("-" not in nm and "_" not in nm and len(nm) <= 16) else 1
        return (1, is_simple, nm)

    ordered_names = sorted(by_mineral.keys(), key=_mineral_sort_key)

    needed_from_cod = max(0, target_total_phases - len(core_phases))
    selected: list[dict[str, Any]] = []

    for norm in ordered_names:
        if len(selected) >= needed_from_cod:
            break
        candidates = by_mineral[norm]
        # Pick representative entry closest to median primary peak d-spacing (robust against unit-cell anomalies)
        scored_cands: list[tuple[float, dict[str, Any], list[list[float]]]] = []
        for cand in candidates:
            pks_sorted = sorted(cand["peaks"], key=lambda x: float(x[1]), reverse=True)
            conv_peaks: list[list[float]] = []
            for tt, rel_i in pks_sorted[:12]:
                d_val = _two_theta_to_d(float(tt), wavelength=1.54184)
                if d_val is not None and 0.9 <= d_val <= 20.0 and float(rel_i) >= 3.0:
                    conv_peaks.append([round(d_val, 4), round(float(rel_i), 1)])
            if len(conv_peaks) >= 4:
                scored_cands.append((conv_peaks[0][0], cand, conv_peaks[:10]))
        if not scored_cands:
            continue
        scored_cands.sort(key=lambda t: t[0])
        _, rep_entry, rep_peaks = scored_cands[len(scored_cands) // 2]

        disp_name = str(rep_entry.get("name", norm)).strip()
        raw_formula = _format_formula_subscripts(str(rep_entry.get("formula", "")))
        crystal_sys = str(rep_entry.get("system", "Unknown")).strip().title()
        cod_ref = str(rep_entry.get("info", "COD")).strip()
        slug = re.sub(r"[^a-z0-9]+", "_", norm).strip("_")[:40]

        selected.append(
            {
                "phase_id": f"COD_{slug}",
                "phase_name": f"{disp_name} ({raw_formula})" if raw_formula and len(raw_formula) <= 22 else disp_name,
                "formula": raw_formula or disp_name,
                "crystal_system": crystal_sys,
                "category": classify_mineral_category(disp_name, raw_formula),
                "reference_code": cod_ref,
                "peaks": rep_peaks,
            }
        )

    return core_phases + selected


def export_xrd_reference_json(
    models_dir: Path | None = None,
    cod_json_path: Path | None = None,
    target_total_phases: int = 1500,
    force: bool = False,
) -> Path:
    """Write lightweight compact XRD reference peak database to ``models/xrd_peaks_ref.json``."""
    out_dir = models_dir or (get_project_root() / "models")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "xrd_peaks_ref.json"

    cod_src = cod_json_path or (get_project_root() / "data" / "raw" / "open" / "xrd" / "cod_minerals_xrd.json")
    if not force and not cod_src.exists() and out_path.exists():
        try:
            existing = json.loads(out_path.read_text(encoding="utf-8"))
            if int(existing.get("n_phases", 0)) >= 100:
                return out_path
        except Exception:
            pass

    phases = build_expanded_xrd_library(
        cod_json_path=cod_src,
        target_total_phases=target_total_phases,
    )
    payload = {
        "schema_version": "2.0",
        "description": "Curated standard + AMCSD/COD (CC0) powder XRD peak d-spacings (Angstrom)",
        "n_phases": len(phases),
        "phases": phases,
    }
    # Compact separators keep 440+ phases cleanly < 250 KB on disk
    out_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    _load_indexed_xrd_phases.cache_clear()
    return out_path


@lru_cache(maxsize=4)
def _load_indexed_xrd_phases(resolved_path: str, mtime_ns: int) -> tuple[dict[str, Any], ...]:
    """Load & pre-index XRD phase peak arrays into RAM once per file version (< 5 MB)."""
    path = Path(resolved_path)
    if resolved_path == "__BUILTIN__" or not path.exists():
        raw_phases = list(XRD_BUILTIN_PHASES) + list(EXTRA_STANDARD_PHASES)
    else:
        data = json.loads(path.read_text(encoding="utf-8"))
        raw_phases = data.get("phases", []) or list(XRD_BUILTIN_PHASES)

    indexed: list[dict[str, Any]] = []
    for ph in raw_phases:
        peaks_raw = ph.get("peaks", [])
        if not peaks_raw:
            continue
        parsed_rows: list[tuple[float, float, str]] = []
        for pk in peaks_raw:
            d_val = float(pk[0])
            i_val = float(pk[1])
            hkl = str(pk[2]) if len(pk) > 2 else ""
            if d_val > 0.0 and i_val > 0.0:
                parsed_rows.append((d_val, i_val, hkl))
        if not parsed_rows:
            continue

        # Sort peaks by relative intensity descending for top-3 major-peak prioritization
        parsed_by_int = sorted(parsed_rows, key=lambda r: r[1], reverse=True)
        d_arr = np.asarray([r[0] for r in parsed_by_int], dtype=np.float64)
        i_arr = np.asarray([r[1] for r in parsed_by_int], dtype=np.float64)
        hkl_list = [r[2] for r in parsed_by_int]
        category = str(ph.get("category") or classify_mineral_category(str(ph.get("phase_name", "")), str(ph.get("formula", ""))))

        indexed.append(
            {
                "phase_id": str(ph.get("phase_id", "")),
                "phase_name": str(ph.get("phase_name", "")),
                "formula": str(ph.get("formula", "")),
                "crystal_system": str(ph.get("crystal_system", "")),
                "category": category,
                "reference_code": str(ph.get("reference_code", "")),
                "d_arr": d_arr,
                "i_arr": i_arr,
                "hkl_list": hkl_list,
            }
        )
    return tuple(indexed)


def load_xrd_phases(models_dir: Path | None = None) -> list[dict[str, Any]]:
    """Load compact XRD reference peaks from JSON (falling back to built-ins if absent)."""
    m_dir = models_dir or (get_project_root() / "models")
    json_path = m_dir / "xrd_peaks_ref.json"
    if json_path.exists():
        indexed = _load_indexed_xrd_phases(str(json_path.resolve()), int(json_path.stat().st_mtime_ns))
    else:
        indexed = _load_indexed_xrd_phases("__BUILTIN__", 0)

    # Return JSON-friendly copies
    out: list[dict[str, Any]] = []
    for item in indexed:
        peaks = [
            [float(d), float(i), hkl] if hkl else [float(d), float(i)]
            for d, i, hkl in zip(item["d_arr"], item["i_arr"], item["hkl_list"])
        ]
        out.append(
            {
                "phase_id": item["phase_id"],
                "phase_name": item["phase_name"],
                "formula": item["formula"],
                "crystal_system": item["crystal_system"],
                "category": item["category"],
                "reference_code": item["reference_code"],
                "peaks": peaks,
            }
        )
    return out


def match_xrd_phases(
    observed_peaks: list[dict[str, Any]],
    wavelength_angstrom: float,
    two_theta_range: tuple[float, float] = (5.0, 90.0),
    d_tol: float = 0.04,
    top_k: int = 5,
    models_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Fast vectorized Bragg d-spacing & relative-intensity phase search-match (< 50 ms).

    Prioritizes the top-3 strongest reference reflections (major peaks) with higher
    weights so coincidental weak-peak overlaps cannot outrank the true crystal phase.
    """
    m_dir = models_dir or (get_project_root() / "models")
    json_path = m_dir / "xrd_peaks_ref.json"
    if json_path.exists():
        phases = _load_indexed_xrd_phases(str(json_path.resolve()), int(json_path.stat().st_mtime_ns))
    else:
        phases = _load_indexed_xrd_phases("__BUILTIN__", 0)

    if not observed_peaks or not phases:
        return []

    obs_d = np.asarray([float(p["d_spacing_a"]) for p in observed_peaks], dtype=np.float64)
    obs_rel = np.asarray(
        [float(p.get("relative_intensity_pct", 0.0)) for p in observed_peaks],
        dtype=np.float64,
    )
    obs_order = np.argsort(obs_d)
    obs_d_sorted = obs_d[obs_order]
    obs_rel_sorted = obs_rel[obs_order]

    tt_min, tt_max = float(two_theta_range[0]), float(two_theta_range[1])
    d_max_bound = float(_two_theta_to_d(max(0.6, tt_min - 0.5), wavelength_angstrom) or 100.0)
    d_min_bound = float(_two_theta_to_d(min(174.0, tt_max + 0.5), wavelength_angstrom) or 0.5)

    # Pre-packed vectorized matrix search across all 1,500 phases simultaneously (< 10 ms)
    n_ph = len(phases)
    max_k = max(len(ph["d_arr"]) for ph in phases)
    d_mat = np.full((n_ph, max_k), -1.0, dtype=np.float64)
    i_mat = np.zeros((n_ph, max_k), dtype=np.float64)
    for row_i, ph in enumerate(phases):
        m_len = len(ph["d_arr"])
        d_mat[row_i, :m_len] = ph["d_arr"]
        i_mat[row_i, :m_len] = ph["i_arr"]

    in_win_mat = (d_mat >= d_min_bound) & (d_mat <= d_max_bound)
    n_in_win_arr = np.sum(in_win_mat, axis=1)
    # Compact in-window peaks leftwards so columns 0..2 are always the top-3 major peaks
    # (already sorted descending per phase)
    cand_indices = np.flatnonzero(n_in_win_arr >= 2)
    if len(cand_indices) == 0:
        return []

    n_cand = len(cand_indices)
    d_sub = d_mat[cand_indices]
    i_sub = i_mat[cand_indices]
    mask_sub = in_win_mat[cand_indices]

    # Single vectorized searchsorted over all (n_cand * max_k) reference peaks
    pos_flat = np.searchsorted(obs_d_sorted, d_sub.ravel())
    left_idx = np.clip(pos_flat - 1, 0, len(obs_d_sorted) - 1)
    right_idx = np.clip(pos_flat, 0, len(obs_d_sorted) - 1)
    d_flat = d_sub.ravel()
    dl = np.abs(obs_d_sorted[left_idx] - d_flat)
    dr = np.abs(obs_d_sorted[right_idx] - d_flat)
    use_right = dr < dl
    best_diffs_mat = np.where(use_right, dr, dl).reshape(n_cand, max_k)
    best_obs_idx_mat = np.where(use_right, right_idx, left_idx).reshape(n_cand, max_k)
    best_obs_mat = np.where(use_right, obs_rel_sorted[right_idx], obs_rel_sorted[left_idx]).reshape(n_cand, max_k)
    hit_mat = mask_sub & (best_diffs_mat <= d_tol)

    n_hits_arr = np.sum(hit_mat, axis=1)
    valid_hit_rows = np.flatnonzero(n_hits_arr > 0)
    if len(valid_hit_rows) == 0:
        return []

    # Score candidate rows with hits (one-to-one obs deduplication prevents dense minerals
    # from inflating hits by double-matching the same observed peak).
    denom_prox = max(d_tol * 1.15, 1e-6)
    prox_all = np.maximum(0.0, 1.0 - (best_diffs_mat / denom_prox))
    results: list[dict[str, Any]] = []
    for local_r in valid_hit_rows.tolist():
        p_idx = int(cand_indices[local_r])
        m_row = mask_sub[local_r]
        d_win = d_sub[local_r][m_row]
        i_win = i_sub[local_r][m_row]
        n_in_win = len(d_win)
        best_diffs = best_diffs_mat[local_r][m_row]
        best_obs_i = best_obs_mat[local_r][m_row]
        best_obs_pos = best_obs_idx_mat[local_r][m_row]
        raw_hit_mask = hit_mat[local_r][m_row]
        if not np.any(raw_hit_mask):
            continue

        # Enforce 1-to-1 observed peak matching: keep closest ref peak per observed peak
        hit_mask = np.zeros(n_in_win, dtype=bool)
        obs_best_ref: dict[int, tuple[float, int]] = {}
        for r_pos in np.flatnonzero(raw_hit_mask).tolist():
            o_id = int(best_obs_pos[r_pos])
            diff_val = float(best_diffs[r_pos])
            prev = obs_best_ref.get(o_id)
            if prev is None or diff_val < prev[0]:
                obs_best_ref[o_id] = (diff_val, r_pos)
        for _d, chosen_r in obs_best_ref.values():
            hit_mask[chosen_r] = True

        n_hits = int(np.sum(hit_mask))
        if n_hits == 0:
            continue

        n_major_window = min(3, n_in_win)
        major_hits = int(np.sum(hit_mask[:n_major_window]))
        if major_hits == 0:
            continue

        pos_weights = np.sqrt(np.maximum(i_win, 1.0)) * np.where(np.arange(n_in_win) < 3, 2.5, 1.0)
        total_weight = float(np.sum(pos_weights))
        prox = prox_all[local_r][m_row]
        matched_weight = float(np.sum(pos_weights[hit_mask] * prox[hit_mask]))

        weighted_recall = matched_weight / max(total_weight, 1e-9)
        hit_ratio = n_hits / max(n_in_win, 1)
        major_coverage = major_hits / float(n_major_window)

        obs_v = np.where(hit_mask, best_obs_i, 0.0)
        ref_v = i_win
        denom = float(np.linalg.norm(obs_v) * np.linalg.norm(ref_v))
        int_cos = float(np.dot(obs_v, ref_v) / denom) if denom > 1e-12 else 0.0

        max_obs_matched = float(np.max(best_obs_i[hit_mask])) / 100.0
        major_hit_mask = hit_mask[:n_major_window]
        mean_obs_at_major = float(np.mean(best_obs_i[:n_major_window][major_hit_mask])) / 100.0
        raw_score = (
            0.38 * weighted_recall
            + 0.22 * major_coverage
            + 0.15 * int_cos
            + 0.10 * hit_ratio
            + 0.15 * min(1.0, mean_obs_at_major / 0.60)
        )
        obs_strength_gate = 0.35 + 0.65 * min(1.0, max_obs_matched / 0.25)
        peak_count_gate = 0.80 + 0.20 * min(1.0, n_hits / 4.0)
        score = float(min(1.0, raw_score * obs_strength_gate * peak_count_gate))
        if score < 0.24:
            continue

        mean_err = float(np.mean(best_diffs[hit_mask]))
        ref_major_count = max(int(np.sum(i_win >= 20.0)), min(3, n_in_win))
        phase = phases[p_idx]
        hkl_list: list[str] = phase["hkl_list"]
        # Map m_row back to phase's own hkl_list length
        m_len = len(hkl_list)
        results.append(
            {
                "phase_id": phase["phase_id"],
                "phase_name": phase["phase_name"],
                "formula": phase["formula"],
                "crystal_system": phase["crystal_system"],
                "category": phase["category"],
                "reference_code": phase["reference_code"],
                "score": round(score * 100.0, 1),
                "match_score": round(score, 4),
                "matched_peaks": n_hits,
                "ref_major_peaks": int(ref_major_count),
                "total_ref_peaks": n_in_win,
                "mean_abs_delta_d_a": round(mean_err, 4),
                "_d_win": d_win,
                "_i_win": i_win,
                "_hkl_win": [hkl_list[idx] for idx in np.flatnonzero(m_row[:m_len])],
            }
        )

    results.sort(key=lambda r: (r["match_score"], r["matched_peaks"], -r["mean_abs_delta_d_a"]), reverse=True)
    top_items = results[:top_k]
    for rank_idx, item in enumerate(top_items, start=1):
        d_win = item.pop("_d_win")
        i_win = item.pop("_i_win")
        hkl_win = item.pop("_hkl_win")
        sin_t = np.clip(wavelength_angstrom / (2.0 * d_win), 1e-6, 0.999999)
        tt_win = 2.0 * np.degrees(np.arcsin(sin_t))
        tt_order = np.argsort(tt_win)
        item["rank"] = rank_idx
        item["stick_2theta"] = [round(float(tt_win[idx]), 3) for idx in tt_order]
        item["stick_intensity"] = [round(float(i_win[idx]), 1) for idx in tt_order]
        item["stick_hkl"] = [hkl_win[idx] for idx in tt_order]
    return top_items
