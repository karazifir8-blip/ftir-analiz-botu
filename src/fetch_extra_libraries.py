"""Download open-access ATR-FTIR / condensed-phase IR libraries into ``data/raw/open/extra/``.

Existing v2 targets (kept idempotent):
  1. SWGDRUG IR Library (JCAMP + compound list) -> ``Organic_Pharma``
  2. FLOPP & FLOPP-e (ACS Figshare 17070059) -> ``Polymer_Plastic``
  3. Open Specy / Primpke (Zenodo 7772572) -> ``Polymer_Plastic`` / ``Natural_Herbal_Paint``
  4. Latvian Herbal Medicines (Zenodo 16892975) -> check availability

New v3 targets:
  5. MNHN Paris ATR-FTIR (Zenodo 10658337) -> ``FTIR-ATR/**/*.dx`` + Excel metadata
  6. FTIR-Plastics (Zenodo 10736650 / 11176740) -> sampled 4 cm^-1 industrial polymers
  7. QIBChemometrics (GitHub CC0-1.0) -> ATR-FTIR food, olive oils, wine libraries
  8. NIST Chemistry WebBook (condensed-phase only) -> ~300-500 verified JCAMP-DX organics
"""

from __future__ import annotations

import io
import json
import re
import time
import urllib.parse
import zipfile
import zlib
from itertools import zip_longest
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from src.open_loaders import _parse_jcamp_affn_text
from src.utils import get_project_root


USER_AGENT = "ftir-ml-fetcher/3.0 (chemometrics-portfolio; polite-cached)"


# Representative laboratory organics, solvents & pharmaceutical APIs organized by family
# and interleaved round-robin so partial target runs span all functional groups evenly.
NIST_CANDIDATE_FAMILIES: dict[str, list[str]] = {
    "carboxylic_acids": [
        "acetic acid", "formic acid", "propanoic acid", "butanoic acid", "pentanoic acid",
        "hexanoic acid", "octanoic acid", "decanoic acid", "dodecanoic acid", "tetradecanoic acid",
        "hexadecanoic acid", "octadecanoic acid", "oleic acid", "linoleic acid", "acrylic acid",
        "methacrylic acid", "crotonic acid", "sorbic acid", "benzoic acid", "salicylic acid",
        "2-chlorobenzoic acid", "4-chlorobenzoic acid", "4-nitrobenzoic acid", "4-methylbenzoic acid",
        "4-hydroxybenzoic acid", "4-aminobenzoic acid", "4-methoxybenzoic acid", "phthalic acid",
        "terephthalic acid", "isophthalic acid", "oxalic acid", "malonic acid", "succinic acid",
        "glutaric acid", "adipic acid", "maleic acid", "fumaric acid", "citric acid",
        "tartaric acid", "malic acid", "lactic acid", "glycolic acid", "mandelic acid",
        "cinnamic acid", "phenylacetic acid", "nicotinic acid", "isonicotinic acid",
        "trichloroacetic acid", "trifluoroacetic acid", "chloroacetic acid", "gallic acid",
        "vanillic acid", "ferulic acid", "caffeic acid", "ascorbic acid", "abietic acid",
    ],
    "esters_lactones": [
        "methyl acetate", "ethyl acetate", "propyl acetate", "butyl acetate", "isobutyl acetate",
        "isoamyl acetate", "vinyl acetate", "benzyl acetate", "phenyl acetate", "methyl formate",
        "ethyl formate", "methyl propionate", "ethyl propionate", "methyl butyrate", "ethyl butyrate",
        "methyl benzoate", "ethyl benzoate", "benzyl benzoate", "methyl salicylate", "ethyl salicylate",
        "phenyl salicylate", "dimethyl phthalate", "diethyl phthalate", "dibutyl phthalate",
        "dimethyl terephthalate", "ethyl acetoacetate", "diethyl malonate", "diethyl oxalate",
        "dimethyl carbonate", "diethyl carbonate", "propylene carbonate", "ethylene carbonate",
        "methyl methacrylate", "ethyl acrylate", "butyl acrylate", "methyl cinnamate",
        "ethyl cinnamate", "triacetin", "tributyrin", "gamma-butyrolactone", "epsilon-caprolactone",
        "coumarin", "delta-valerolactone", "methyl laurate", "methyl oleate", "methyl stearate",
        "ethyl lactate", "isopropyl myristate", "ethyl chloroacetate", "ethyl cyanoacetate",
        "methyl anthranilate", "linalyl acetate", "geranyl acetate", "bornyl acetate",
    ],
    "ketones_aldehydes": [
        "acetone", "2-butanone", "2-pentanone", "3-pentanone", "4-methyl-2-pentanone",
        "2-hexanone", "2-heptanone", "2-octanone", "cyclopentanone", "cyclohexanone",
        "2-methylcyclohexanone", "acetophenone", "propiophenone", "benzophenone",
        "4-methylacetophenone", "4-chloroacetophenone", "4-methoxyacetophenone",
        "chalcone", "benzil", "benzoin", "anthraquinone", "1,4-naphthoquinone",
        "camphor", "fenchone", "carvone", "menthone", "isophorone", "mesityl oxide",
        "acetylacetone", "2,5-hexanedione", "dibenzyl ketone", "fluorenone",
        "benzaldehyde", "4-chlorobenzaldehyde", "4-methoxybenzaldehyde", "4-nitrobenzaldehyde",
        "4-hydroxybenzaldehyde", "salicylaldehyde", "vanillin", "ethyl vanillin",
        "cinnamaldehyde", "furfural", "butyraldehyde", "valeraldehyde", "heptanal",
        "octanal", "citral", "2-thiophenecarboxaldehyde", "1-naphthaldehyde",
    ],
    "alcohols_phenols": [
        "methanol", "ethanol", "1-propanol", "2-propanol", "1-butanol", "2-butanol",
        "2-methyl-1-propanol", "tert-butanol", "1-pentanol", "3-methyl-1-butanol",
        "1-hexanol", "1-heptanol", "1-octanol", "1-decanol", "1-dodecanol", "1-hexadecanol",
        "1-octadecanol", "cyclopentanol", "cyclohexanol", "menthol", "borneol",
        "geraniol", "linalool", "citronellol", "terpineol", "benzyl alcohol",
        "2-phenylethanol", "cinnamyl alcohol", "furfuryl alcohol", "tetrahydrofurfuryl alcohol",
        "ethylene glycol", "1,2-propanediol", "1,3-propanediol", "1,4-butanediol",
        "glycerol", "pentaerythritol", "sorbitol", "mannitol", "xylitol",
        "phenol", "2-methylphenol", "3-methylphenol", "4-methylphenol", "2-chlorophenol",
        "4-chlorophenol", "4-nitrophenol", "4-methoxyphenol", "2-methoxyphenol",
        "eugenol", "thymol", "carvacrol", "1-naphthol", "2-naphthol",
        "catechol", "resorcinol", "hydroquinone", "pyrogallol", "bisphenol a",
        "butylated hydroxytoluene",
    ],
    "amines_amides_nitriles": [
        "butylamine", "hexylamine", "octylamine", "diethylamine", "triethylamine",
        "diisopropylamine", "tributylamine", "ethylenediamine", "hexamethylenediamine",
        "ethanolamine", "diethanolamine", "triethanolamine", "cyclohexylamine",
        "benzylamine", "piperidine", "morpholine", "pyrrolidine", "piperazine",
        "aniline", "N-methylaniline", "N,N-dimethylaniline", "2-chloroaniline",
        "4-chloroaniline", "4-nitroaniline", "4-methoxyaniline", "o-toluidine",
        "p-toluidine", "1-naphthylamine", "diphenylamine", "carbazole", "imidazole",
        "formamide", "N-methylformamide", "N,N-dimethylformamide", "N,N-dimethylacetamide",
        "acetamide", "benzamide", "acetanilide", "salicylamide", "nicotinamide",
        "urea", "thiourea", "succinimide", "phthalimide", "epsilon-caprolactam",
        "2-pyrrolidone", "N-methyl-2-pyrrolidone", "acetonitrile", "propionitrile",
        "butyronitrile", "benzonitrile", "malononitrile", "acrylonitrile",
    ],
    "aromatics_heterocycles": [
        "benzene", "toluene", "o-xylene", "m-xylene", "p-xylene", "ethylbenzene",
        "cumene", "styrene", "mesitylene", "naphthalene", "anthracene", "phenanthrene",
        "pyrene", "biphenyl", "fluorene", "tetralin", "indene", "chlorobenzene",
        "bromobenzene", "iodobenzene", "fluorobenzene", "1,2-dichlorobenzene",
        "1,4-dichlorobenzene", "1,2,4-trichlorobenzene", "nitrobenzene",
        "2-nitrotoluene", "4-nitrotoluene", "1,3-dinitrobenzene", "anisole",
        "phenetole", "diphenyl ether", "benzyl chloride", "pyridine", "2-picoline",
        "4-picoline", "quinoline", "isoquinoline", "indole", "furan", "thiophene",
        "benzothiophene", "benzofuran", "1,10-phenanthroline", "2,2'-bipyridine",
        "pyrazole", "triazole", "pyrimidine", "pyrazine", "acridine",
    ],
    "solvents_ethers_halo_sulfur": [
        "diethyl ether", "dipropyl ether", "dibutyl ether", "methyl tert-butyl ether",
        "tetrahydrofuran", "1,4-dioxane", "1,2-dimethoxyethane", "diglyme",
        "diethylene glycol", "triethylene glycol", "dichloromethane", "chloroform",
        "carbon tetrachloride", "1,2-dichloroethane", "1,1,1-trichloroethane",
        "trichloroethylene", "tetrachloroethylene", "1-bromobutane", "1-chlorobutane",
        "cyclohexane", "hexane", "heptane", "octane", "decane", "dodecane",
        "hexadecane", "isooctane", "methylcyclohexane", "cyclopentane",
        "dimethyl sulfoxide", "sulfolane", "carbon disulfide", "ethanethiol",
        "thiophenol", "dimethyl sulfone", "toluenesulfonic acid", "triethyl phosphate",
        "tributyl phosphate", "triphenylphosphine", "triphenylphosphine oxide",
        "hexamethyldisiloxane",
    ],
    "pharma_biomolecules": [
        "aspirin", "acetaminophen", "caffeine", "theophylline", "theobromine",
        "phenacetin", "antipyrine", "benzocaine", "lidocaine", "procaine",
        "tetracaine", "sulfanilamide", "sulfamethoxazole", "sulfadiazine",
        "isoniazid", "pyrazinamide", "chloramphenicol", "metronidazole",
        "carbamazepine", "phenytoin", "phenobarbital", "chlorpromazine",
        "papaverine", "quinine", "atropine", "ephedrine", "nicotine", "cholesterol",
        "testosterone", "progesterone", "estradiol", "hydrocortisone",
        "riboflavin", "pyridoxine", "thiamine", "tocopherol", "glucose", "fructose",
        "sucrose", "lactose", "maltose", "glycine", "alanine", "valine", "leucine",
        "isoleucine", "phenylalanine", "tyrosine", "tryptophan", "proline", "serine",
        "cysteine", "methionine", "glutamic acid", "aspartic acid", "urea", "creatinine",
        "uric acid", "adenine", "guanine", "cytosine", "thymine", "uracil",
        "methylparaben", "propylparaben", "saccharin",
    ],
    "resins_monomers_adhesives": [
        "bisphenol a diglycidyl ether", "epichlorohydrin", "cyanuric acid", "melamine",
        "2,4-toluene diisocyanate", "4,4'-methylenediphenyl diisocyanate",
        "hexamethylene diisocyanate", "isophorone diisocyanate", "phthalic anhydride",
        "maleic anhydride", "succinic anhydride", "trimellitic anhydride",
        "pyromellitic dianhydride", "methyl methacrylate", "ethyl methacrylate",
        "butyl methacrylate", "2-hydroxyethyl methacrylate", "acrylamide",
        "poly(methyl methacrylate)", "poly(vinyl acetate)", "poly(ethylene terephthalate)",
        "polydimethylsiloxane", "octamethylcyclotetrasiloxane", "hexamethyldisilazane",
        "allyl alcohol", "glycidyl methacrylate", "styrene oxide", "divinylbenzene",
        "vinylidene chloride", "furfurylamine", "diethylene triamine",
        "triethylenetetramine", "dimethylformamide", "glutaraldehyde",
        "paraformaldehyde", "hexamethylenetetramine",
    ],
    "elastomers_additives": [
        "isoprene", "chloroprene", "alpha-methylstyrene", "dicyclopentadiene",
        "1,5-cyclooctadiene", "2-ethylhexyl acrylate", "calcium stearate",
        "zinc stearate", "barium stearate", "erucamide", "oleamide",
        "dioctyl phthalate", "bis(2-ethylhexyl) phthalate", "dioctyl adipate",
        "dibutyl sebacate", "tributyl citrate", "triethyl citrate",
        "tricresyl phosphate", "triphenyl phosphate", "tris(2-chloroethyl) phosphate",
        "2,6-di-tert-butylphenol", "phenothiazine", "benzotriazole",
        "2-mercaptobenzothiazole", "tetramethylthiuram disulfide", "azodicarbonamide",
        "diphenylguanidine", "squalene", "octacosane", "eicosane", "triacontane",
        "docosanoic acid", "12-hydroxystearic acid",
    ],
    "pharma_excipients_surfactants": [
        "cellulose", "methyl cellulose", "carboxymethyl cellulose", "ethyl cellulose",
        "hydroxypropyl cellulose", "starch", "amylose", "dextran", "pectin",
        "alginic acid", "sodium alginate", "chitosan", "gelatin",
        "polyethylene glycol", "polypropylene glycol", "polyvinylpyrrolidone",
        "poly(vinyl alcohol)", "polysorbate 80", "sorbitan monostearate",
        "sodium dodecyl sulfate", "cetyltrimethylammonium bromide",
        "benzalkonium chloride", "cetyl alcohol", "stearyl alcohol",
        "glycerol monostearate", "magnesium stearate", "trehalose",
        "beta-cyclodextrin", "d-mannitol", "d-sorbitol", "alpha-lactose",
        "carboxymethylcellulose sodium", "l-tartaric acid", "sodium lauryl sulfate",
        "triethanolamine", "myristic acid",
    ],
    "lab_inorganics_salts": [
        "zinc oxide", "titanium dioxide", "silicon dioxide", "calcium carbonate",
        "barium sulfate", "magnesium oxide", "aluminum oxide", "iron(iii) oxide",
        "copper(ii) oxide", "magnesium hydroxide", "calcium hydroxide",
        "sodium carbonate", "sodium bicarbonate", "potassium carbonate",
        "sodium sulfate", "potassium sulfate", "magnesium sulfate",
        "calcium sulfate", "ammonium sulfate", "sodium nitrate",
        "potassium nitrate", "ammonium nitrate", "ammonium chloride",
        "potassium dihydrogen phosphate", "sodium phosphate", "calcium phosphate",
        "sodium acetate", "potassium acetate", "sodium benzoate", "sodium citrate",
        "boric acid", "sodium tetraborate", "potassium ferricyanide",
        "potassium thiocyanate", "ammonium dihydrogen phosphate",
    ],
    "solvents_reagents_v6": [
        "1-propanol", "2-methoxyethanol", "2-ethoxyethanol", "2-butoxyethanol",
        "propylene glycol methyl ether", "diacetone alcohol", "tetrahydropyran",
        "cyclopentyl methyl ether", "2-methyltetrahydrofuran", "anisole",
        "veratrole", "dipropylene glycol", "hexylene glycol", "1,3-butanediol",
        "1,2-butanediol", "1,5-pentanediol", "1,6-hexanediol", "neopentyl glycol",
        "trimethylolpropane", "triethylene glycol dimethyl ether", "dibenzyl ether",
        "diethyl carbonate", "dibutyl carbonate", "gamma-valerolactone",
        "beta-propiolactone", "diethyl adipate", "diethyl succinate", "diethyl glutarate",
        "dimethyl adipate", "dimethyl succinate", "dimethyl glutarate",
        "ethyl caproate", "ethyl caprylate", "ethyl decanoate", "ethyl laurate",
        "ethyl myristate", "ethyl palmitate", "ethyl stearate", "ethyl oleate",
        "butyl stearate", "butyl oleate", "methyl palmitate", "methyl myristate",
        "isobutyl isobutyrate", "ethyl isobutyrate", "propyl propionate", "butyl propionate",
        "pentyl acetate", "hexyl acetate", "octyl acetate", "cyclohexanol acetate",
        "cyclohexyl acetate", "2-butoxyethyl acetate", "ethylene glycol diacetate",
        "propylene glycol diacetate", "ethyl benzoate", "propyl benzoate", "isopropyl benzoate",
        "isobutyl benzoate", "butyl benzoate", "ethyl phenylacetate", "methyl phenylacetate",
        "phenyl benzoate", "p-cresyl acetate", "geranyl butyrate", "citronellyl acetate",
        "terpinyl acetate", "methyl cyclopentane", "ethylcyclohexane", "decahydronaphthalene",
        "isobutylbenzene", "sec-butylbenzene", "tert-butylbenzene", "propylbenzene",
        "n-butylbenzene", "1,2,3-trimethylbenzene", "1,2,4-trimethylbenzene",
        "p-cymene", "durene", "bibenzyl", "stilbene", "diphenylmethane", "triphenylmethane",
        "acenaphthene", "acenaphthylene", "fluoranthene", "chrysene", "benzanthracene",
        "dibenzofuran", "xanthene", "thianthrene", "phenoxazine",
    ],
    "organic_acids_anhydrides_v6": [
        "heptanoic acid", "nonanoic acid", "undecanoic acid", "pentadecanoic acid",
        "heptadecanoic acid", "nonadecanoic acid", "arachidic acid", "erucic acid",
        "palmitoleic acid", "ricinoleic acid", "linolenic acid", "sebacic acid",
        "azelaic acid", "suberic acid", "pimelic acid", "dodecanedioic acid",
        "itaconic acid", "citraconic acid", "mesaconic acid", "aconitic acid",
        "muconic acid", "trimesic acid", "trimellitic acid", "pyromellitic acid",
        "naphthalic acid", "1-naphthoic acid", "2-naphthoic acid", "diphenylacetic acid",
        "benzilic acid", "2-phenoxyacetic acid", "3-phenylpropionic acid", "4-phenylbutyric acid",
        "3-chlorobenzoic acid", "2-bromobenzoic acid", "3-bromobenzoic acid", "4-bromobenzoic acid",
        "2-fluorobenzoic acid", "3-fluorobenzoic acid", "4-fluorobenzoic acid",
        "2-iodobenzoic acid", "4-iodobenzoic acid", "2-nitrobenzoic acid", "3-nitrobenzoic acid",
        "3,5-dinitrobenzoic acid", "2-methylbenzoic acid", "3-methylbenzoic acid",
        "2-methoxybenzoic acid", "3-methoxybenzoic acid", "3,4-dimethoxybenzoic acid",
        "3,4,5-trimethoxybenzoic acid", "2-aminobenzoic acid", "3-aminobenzoic acid",
        "3-hydroxybenzoic acid", "2,4-dihydroxybenzoic acid", "2,5-dihydroxybenzoic acid",
        "3,4-dihydroxybenzoic acid", "2-furoic acid", "2-thiophenecarboxylic acid",
        "picolinic acid", "quinaldic acid", "pyruvic acid", "levulinic acid",
        "2-oxoglutaric acid", "gluconic acid", "glucuronic acid", "shikimic acid",
        "quinic acid", "acetic anhydride", "propionic anhydride", "butyric anhydride",
        "benzoic anhydride", "glutaric anhydride", "itaconic anhydride",
        "tetrahydrophthalic anhydride", "hexahydrophthalic anhydride", "nadic anhydride",
        "dibromoacetic acid", "dichloroacetic acid", "2-chloropropionic acid",
        "3-chloropropionic acid", "bromoacetic acid", "iodoacetic acid",
        "heptafluorobutyric acid", "pentafluoropropionic acid", "undecylenic acid",
    ],
    "amines_amides_nitriles_u_v6": [
        "propylamine", "isopropylamine", "isobutylamine", "sec-butylamine", "tert-butylamine",
        "pentylamine", "heptylamine", "nonylamine", "decylamine", "dodecylamine",
        "tetradecylamine", "hexadecylamine", "octadecylamine", "oleylamine",
        "dipropylamine", "diisobutylamine", "dibutylamine", "dipentylamine", "dihexylamine",
        "dioctylamine", "dicyclohexylamine", "dibenzylamine", "tripropylamine",
        "triisobutylamine", "tripentylamine", "trioctylamine", "tribenzylamine",
        "triphenylamine", "N-ethyldiisopropylamine", "1,2-diaminopropane",
        "1,3-diaminopropane", "1,4-diaminobutane", "1,5-diaminopentane", "1,8-diaminooctane",
        "1,12-diaminododecane", "o-phenylenediamine", "m-phenylenediamine", "p-phenylenediamine",
        "2,4-diaminotoluene", "4,4'-diaminodiphenylmethane", "4,4'-diaminodiphenyl ether",
        "4,4'-diaminodiphenyl sulfone", "m-toluidine", "2,4-dimethylaniline", "2,6-dimethylaniline",
        "3-chloroaniline", "2-bromoaniline", "4-bromoaniline", "2-fluoroaniline", "4-fluoroaniline",
        "2-nitroaniline", "3-nitroaniline", "2-methoxyaniline", "3-methoxyaniline",
        "2-aminophenol", "3-aminophenol", "4-aminophenol", "4-dimethylamino-pyridine",
        "N-methylacetamide", "N-ethylacetamide", "propionamide", "butyramide", "valeramide",
        "hexanamide", "octanamide", "decanamide", "dodecanamide", "stearamide",
        "palmitamide", "myristamide", "methacrylamide", "N-isopropylacrylamide",
        "N,N-dimethylacrylamide", "N-methylbenzamide", "N,N-diethylbenzamide",
        "4-methylbenzamide", "4-chlorobenzamide", "4-nitrobenzamide", "hippuric acid",
        "adipamide", "oxamide", "malonamide", "succinamide", "biuret", "dicyandiamide",
        "guanidine carbonate", "acetoguanamine", "benzoguanamine", "valeronitrile",
        "hexanenitrile", "heptanenitrile", "octanenitrile", "decanenitrile", "dodecanenitrile",
        "adiponitrile", "succinonitrile", "glutaronitrile", "phthalonitrile", "terephthalonitrile",
        "phenylacetonitrile", "o-tolunitrile", "m-tolunitrile", "p-tolunitrile",
        "4-chlorobenzonitrile", "4-methoxybenzonitrile", "4-nitrobenzonitrile",
        "2-aminobenzonitrile", "1-naphthonitrile", "2-cyanopyridine", "3-cyanopyridine",
    ],
    "alcohols_phenols_ethers_v6": [
        "1-nonanol", "1-undecanol", "1-tridecanol", "1-tetradecanol", "1-pentadecanol",
        "1-heptadecanol", "2-octanol", "2-ethyl-1-hexanol", "2-ethyl-1-butanol",
        "isostearyl alcohol", "oleyl alcohol", "behenyl alcohol", "3-pentanol",
        "2-pentanol", "3-hexanol", "2-hexanol", "2-heptanol", "4-heptanol",
        "cycloheptanol", "cyclooctanol", "cyclododecanol", "2-methylcyclohexanol",
        "4-methylcyclohexanol", "4-tert-butylcyclohexanol", "1-phenylethanol",
        "3-phenyl-1-propanol", "diphenylmethanol", "triphenylmethanol", "4-methoxybenzyl alcohol",
        "4-chlorobenzyl alcohol", "4-nitrobenzyl alcohol", "4-methylbenzyl alcohol",
        "piperonyl alcohol", "vanillyl alcohol", "veratryl alcohol", "salicyl alcohol",
        "1,2-hexanediol", "1,2-octanediol", "1,10-decanediol", "1,12-dodecanediol",
        "2,2-dimethyl-1,3-propanediol", "2-butyl-2-ethyl-1,3-propanediol", "dipentaerythritol",
        "meso-erythritol", "adonitol", "myo-inositol", "2-ethylphenol", "3-ethylphenol",
        "4-ethylphenol", "4-propylphenol", "4-isopropylphenol", "4-tert-butylphenol",
        "4-octylphenol", "4-nonylphenol", "2,4-dimethylphenol", "2,6-dimethylphenol",
        "3,5-dimethylphenol", "2,4,6-trimethylphenol", "2,6-diisopropylphenol",
        "2,4-dichlorophenol", "2,4,6-trichlorophenol", "pentachlorophenol", "2-bromophenol",
        "4-bromophenol", "2-fluorophenol", "4-fluorophenol", "2-nitrophenol", "3-nitrophenol",
        "2,4-dinitrophenol", "picric acid", "3-methoxyphenol", "4-ethoxyphenol",
        "4-benzyloxyphenol", "4-phenylphenol", "2-phenylphenol", "4,4'-biphenol",
        "bisphenol f", "bisphenol s", "phloroglucinol", "orcinol", "sesamol",
        "syringol", "isoeugenol", "creosol", "guaiacol", "dibutyl phthalate",
        "diisobutyl phthalate", "diisodecyl phthalate", "diisononyl phthalate",
        "benzyl butyl phthalate", "dicyclohexyl phthalate", "diphenyl phthalate",
        "1,2-dimethoxybenzene", "1,3-dimethoxybenzene", "1,4-dimethoxybenzene",
        "1,2,3-trimethoxybenzene", "1,3,5-trimethoxybenzene", "4-chloroanisole",
        "4-bromoanisole", "4-nitroanisole", "4-methylanisole", "beta-methoxynaphthalene",
    ],
    "ketones_aldehydes_quinones_v6": [
        "2-nonanone", "2-decanone", "2-undecanone", "2-dodecanone", "2-tridecanone",
        "3-heptanone", "4-heptanone", "3-octanone", "5-nonanone", "6-undecanone",
        "3-hexanone", "3-methyl-2-butanone", "3,3-dimethyl-2-butanone",
        "2,4-dimethyl-3-pentanone", "2,6-dimethyl-4-heptanone", "cyclobutanone",
        "cycloheptanone", "cyclooctanone", "cyclododecanone", "3-methylcyclohexanone",
        "4-methylcyclohexanone", "4-tert-butylcyclohexanone", "alpha-tetralone",
        "beta-tetralone", "1-indanone", "2-indanone", "butyrophenone", "valerophenone",
        "hexanophenone", "octanophenone", "decanophenone", "laurophenone",
        "2-chloroacetophenone", "4-bromoacetophenone", "4-fluoroacetophenone",
        "2-hydroxyacetophenone", "4-hydroxyacetophenone", "2-methoxyacetophenone",
        "3-methoxyacetophenone", "2-nitroacetophenone", "3-nitroacetophenone",
        "4-nitroacetophenone", "4-aminoacetophenone", "1-acetonaphthone", "2-acetonaphthone",
        "4-methylbenzophenone", "4-chlorobenzophenone", "4-hydroxybenzophenone",
        "4,4'-dichlorobenzophenone", "4,4'-dimethoxybenzophenone", "xanthone",
        "thioxanthone", "anthrone", "dibenzylideneacetone", "2,3-butanedione",
        "3,4-hexanedione", "1,3-cyclohexanedione", "1,4-cyclohexanedione", "dimedone",
        "1,3-indandione", "isatin", "ninhydrin", "p-benzoquinone", "2-methyl-1,4-benzoquinone",
        "2,5-di-tert-butyl-1,4-benzoquinone", "chloranil", "9,10-phenanthrenequinone",
        "2-methylanthraquinone", "alizarin", "flavone", "flavanone", "chromone",
        "2-methylbenzaldehyde", "3-methylbenzaldehyde", "4-methylbenzaldehyde",
        "2-chlorobenzaldehyde", "3-chlorobenzaldehyde", "2,4-dichlorobenzaldehyde",
        "4-bromobenzaldehyde", "4-fluorobenzaldehyde", "2-nitrobenzaldehyde", "3-nitrobenzaldehyde",
        "2-methoxybenzaldehyde", "3-methoxybenzaldehyde", "3,4-dimethoxybenzaldehyde",
        "3,5-dimethoxybenzaldehyde", "piperonal", "syringaldehyde", "p-isopropylbenzaldehyde",
        "4-tert-butylbenzaldehyde", "4-dimethylaminobenzaldehyde", "2-naphthaldehyde",
        "9-anthraldehyde", "pyrene-1-carboxaldehyde", "2-furaldehyde", "5-methylfurfural",
        "nonanal", "decanal", "undecanal", "dodecanal", "hexanal", "isobutyraldehyde",
    ],
    "resins_polymers_surfactants_v6": [
        "poly(ethylene oxide)", "poly(propylene oxide)", "poly(vinyl chloride)",
        "poly(vinylidene fluoride)", "poly(vinyl butyral)", "poly(vinyl formal)",
        "poly(styrene)", "poly(acrylonitrile)", "poly(acrylic acid)", "poly(methacrylic acid)",
        "poly(ethyl acrylate)", "poly(butyl acrylate)", "poly(butyl methacrylate)",
        "poly(ethyl methacrylate)", "poly(ethylene glycol)", "poly(carbonate)",
        "poly(sulfone)", "poly(ether sulfone)", "poly(imide)", "poly(amide)",
        "poly(caprolactone)", "poly(lactic acid)", "poly(glycolic acid)",
        "poly(hydroxybutyrate)", "poly(vinylpyrrolidone)", "poly(vinyl acetate)",
        "poly(methyl vinyl ether)", "poly(isobutylene)", "poly(butadiene)",
        "poly(chloroprene)", "poly(tetrafluoroethylene)", "poly(vinylidene chloride)",
        "polyaniline", "polypyrrole", "polythiophene", "neoprene", "melamine resin",
        "resole", "novolak", "diglycidyl ether", "butyl glycidyl ether", "phenyl glycidyl ether",
        "neopentyl glycol diglycidyl ether", "1,4-butanediol diglycidyl ether",
        "tris(2-hydroxyethyl) isocyanurate", "hexamethoxymethylmelamine",
        "polyethyleneimine", "dodecylbenzene sulfonic acid", "sodium dodecylbenzenesulfonate",
        "sodium octyl sulfate", "sodium tetradecyl sulfate", "sodium hexadecyl sulfate",
        "sodium stearate", "sodium oleate", "sodium palmitate", "sodium myristate",
        "sodium laurate", "potassium oleate", "potassium stearate", "lithium stearate",
        "aluminum stearate", "sorbitan monolaurate", "sorbitan monopalmitate",
        "sorbitan monooleate", "polysorbate 20", "polysorbate 40", "polysorbate 60",
        "triton x-100", "brij 35", "cetrimonium chloride", "dodecyltrimethylammonium bromide",
        "tetrabutylammonium bromide", "tetrabutylammonium chloride", "tetraethylammonium bromide",
        "benzyltriethylammonium chloride", "benzethonium chloride", "cetylpyridinium chloride",
        "cocamidopropyl betaine", "lauryl alcohol", "myristyl alcohol", "behenic acid",
        "dimethyl terephthalate", "bis(2-hydroxyethyl) terephthalate", "diethylene glycol dibenzoate",
        "triethylene glycol", "tetraethylene glycol", "pentaerythritol tetraacrylate",
        "trimethylolpropane triacrylate", "1,6-hexanediol diacrylate", "tripropylene glycol diacrylate",
        "bisphenol a diacrylate", "vinyl toluene", "allyl methacrylate", "lauryl methacrylate",
        "stearyl methacrylate", "2-hydroxypropyl methacrylate", "N-vinylpyrrolidone",
        "N-vinylcaprolactam", "vinyl chloride", "hexachlorocyclotriphosphazene",
    ],
    "pharma_biomolecules_v6": [
        "ibuprofen", "naproxen", "ketoprofen", "diclofenac", "indomethacin", "piroxicam",
        "meloxicam", "celecoxib", "mefenamic acid", "flurbiprofen", "sulindac",
        "acetaminophen", "tramadol", "codeine", "morphine", "noscapine", "colchicine",
        "allopurinol", "probenecid", "metformin", "glibenclamide", "tolbutamide",
        "glipizide", "pioglitazone", "atenolol", "propranolol", "metoprolol", "bisoprolol",
        "amlodipine", "nifedipine", "verapamil", "diltiazem", "captopril", "enalapril",
        "losartan", "furosemide", "hydrochlorothiazide", "spironolactone", "triamterene",
        "amoxicillin", "ampicillin", "penicillin g", "cephalexin", "tetracycline",
        "doxycycline", "erythromycin", "azithromycin", "ciprofloxacin", "norfloxacin",
        "ofloxacin", "trimethoprim", "sulfapyridine", "sulfathiazole", "sulfamerazine",
        "sulfamethazine", "fluconazole", "ketoconazole", "clotrimazole", "miconazole",
        "acyclovir", "zidovudine", "ribavirin", "amantadine", "diazepam", "alprazolam",
        "lorazepam", "clonazepam", "oxazepam", "amitriptyline", "imipramine", "fluoxetine",
        "sertraline", "haloperidol", "risperidone", "clozapine", "valproic acid",
        "lamotrigine", "gabapentin", "levodopa", "dopamine", "epinephrine", "norepinephrine",
        "serotonin", "histamine", "melatonin", "acetylcholine", "dexamethasone",
        "prednisolone", "prednisone", "cortisone", "betamethasone", "budesonide",
        "estriol", "estrone", "ethinylestradiol", "pregnenolone", "ergosterol",
        "stigmasterol", "beta-sitosterol", "cholic acid", "deoxycholic acid", "ursodeoxycholic acid",
        "lithocholic acid", "bilirubin", "hemin", "biotin", "folic acid", "pantothenic acid",
        "niacinamide", "menadione", "phylloquinone", "retinol", "ergocalciferol",
        "arabinose", "xylose", "ribose", "galactose", "mannose", "rhamnose",
        "cellobiose", "raffinose", "inulin", "glucosamine", "galactosamine",
        "N-acetylglucosamine", "histidine", "lysine", "arginine", "glutamine", "asparagine",
        "threonine", "hydroxyproline", "norleucine", "ornithine", "citrulline",
        "taurine", "beta-alanine", "gamma-aminobutyric acid", "betaine", "sarcosine",
        "quercetin", "rutin", "hesperidin", "naringenin", "catechin", "epicatechin",
        "resveratrol", "curcumin", "piperine", "berberine", "theobromine", "xanthine",
        "hypoxanthine", "allantoin", "barbituric acid", "secobarbital", "amobarbital",
        "pentobarbital", "thiopental", "benzydamine", "cetirizine", "loratadine",
        "diphenhydramine", "chlorpheniramine", "promethazine", "ranitidine", "omeprazole",
        "cimetidine", "famotidine", "metoclopramide", "ondansetron", "loperamide",
        "warfarin", "dicumarol", "phenindione", "clofibrate", "gemfibrozil", "simvastatin",
        "lovastatin", "niacin", "ethylparaben", "butylparaben", "benzylparaben",
        "sodium saccharin", "aspartame", "acesulfame potassium", "sucralose", "cyclamate",
    ],
    "organo_s_p_si_halo_v6": [
        "benzyl mercaptan", "dodecanethiol", "octanethiol", "hexanethiol", "butanethiol",
        "diphenyl disulfide", "dibenzyl disulfide", "dimethyl disulfide", "diethyl disulfide",
        "dimethyl sulfide", "diethyl sulfide", "dibutyl sulfide", "diphenyl sulfide",
        "diphenyl sulfoxide", "dibenzyl sulfoxide", "diphenyl sulfone", "methyl phenyl sulfone",
        "p-toluenesulfonyl chloride", "benzenesulfonyl chloride", "methanesulfonyl chloride",
        "benzenesulfonic acid", "methanesulfonic acid", "ethanesulfonic acid", "camphorsulfonic acid",
        "sulfanilic acid", "taurine", "benzenesulfonamide", "p-toluenesulfonamide",
        "N-butylbenzenesulfonamide", "thioacetamide", "thiobenzamide", "phenylthiourea",
        "diphenylthiourea", "ammonium thiocyanate", "methyl thiocyanate", "phenyl isothiocyanate",
        "trimethyl phosphate", "tris(2-ethylhexyl) phosphate", "trioctylphosphine oxide",
        "trioctylphosphine", "diethyl phosphite", "dimethyl phosphite", "triphenyl phosphite",
        "dimethyl methylphosphonate", "phenylphosphonic acid", "bis(2-ethylhexyl) phosphate",
        "diphenyldichlorosilane", "methyltrichlorosilane", "tetraethyl orthosilicate",
        "tetramethyl orthosilicate", "methyltrimethoxysilane", "phenyltrimethoxysilane",
        "vinyltrimethoxysilane", "3-aminopropyltriethoxysilane", "hexaphenyldisiloxane",
        "octaphenylcyclotetrasiloxane", "decamethylcyclopentasiloxane", "dodecamethylcyclohexasiloxane",
        "trimethylsilyl chloride", "triphenylsilanol", "1,3-dichlorobenzene", "1,3,5-trichlorobenzene",
        "hexachlorobenzene", "1,2-dibromobenzene", "1,3-dibromobenzene", "1,4-dibromobenzene",
        "1,2,4,5-tetrachlorobenzene", "1,4-difluorobenzene", "1,3-difluorobenzene",
        "hexafluorobenzene", "alpha,alpha,alpha-trifluorotoluene", "2-chlorotoluene",
        "3-chlorotoluene", "4-chlorotoluene", "2-bromotoluene", "4-bromotoluene",
        "1-bromonaphthalene", "2-bromonaphthalene", "1-chloronaphthalene", "9-bromoanthracene",
        "benzyl bromide", "phenacyl bromide", "2-bromoethanol", "2-chloroethanol",
        "1,2-dibromoethane", "1,3-dibromopropane", "1,4-dibromobutane", "1,6-dibromohexane",
        "1-bromohexane", "1-bromooctane", "1-bromodecane", "1-bromododecane",
        "1-iodobutane", "1-iodohexane", "1-iodooctane", "bromoform", "iodoform",
        "hexachloroethane", "hexachlorobutadiene", "1,2-dichloropropane", "1,3-dichloropropane",
        "1,4-dichlorobutane", "epibromohydrin", "allyl bromide", "allyl chloride",
    ],
    "inorganics_organometallics_v6": [
        "magnesium carbonate", "strontium carbonate", "barium carbonate", "lithium carbonate",
        "lead carbonate", "copper carbonate", "zinc carbonate", "manganese carbonate",
        "cobalt carbonate", "nickel carbonate", "iron(ii) sulfate", "copper(ii) sulfate",
        "zinc sulfate", "manganese(ii) sulfate", "cobalt(ii) sulfate", "nickel(ii) sulfate",
        "aluminum sulfate", "potassium aluminum sulfate", "sodium bisulfate", "sodium sulfite",
        "sodium metabisulfite", "sodium dithionite", "ammonium persulfate", "potassium persulfate",
        "disodium hydrogen phosphate", "trisodium phosphate", "dipotassium hydrogen phosphate",
        "tripotassium phosphate", "diammonium hydrogen phosphate", "sodium pyrophosphate",
        "sodium tripolyphosphate", "sodium hexametaphosphate", "calcium pyrophosphate",
        "aluminum phosphate", "iron(iii) phosphate", "silver nitrate", "barium nitrate",
        "strontium nitrate", "calcium nitrate", "magnesium nitrate", "zinc nitrate",
        "copper(ii) nitrate", "iron(iii) nitrate", "cobalt(ii) nitrate", "nickel(ii) nitrate",
        "lead(ii) nitrate", "chromium(iii) nitrate", "aluminum nitrate", "potassium nitrite",
        "sodium nitrite", "ammonium acetate", "zinc acetate", "copper(ii) acetate",
        "calcium acetate", "magnesium acetate", "barium acetate", "lead(ii) acetate",
        "nickel(ii) acetate", "cobalt(ii) acetate", "manganese(ii) acetate", "lithium acetate",
        "sodium formate", "potassium formate", "calcium formate", "sodium oxalate",
        "potassium oxalate", "calcium oxalate", "ammonium oxalate", "iron(ii) oxalate",
        "sodium tartrate", "potassium tartrate", "potassium sodium tartrate", "potassium hydrogen tartrate",
        "calcium citrate", "potassium citrate", "tripotassium citrate", "ammonium citrate",
        "sodium gluconate", "calcium gluconate", "sodium salicylate", "potassium benzoate",
        "calcium propionate", "sodium propionate", "potassium sorbate", "sodium sorbate",
        "sodium borohydride", "ammonium bicarbonate", "ammonium carbonate", "ammonium molybdate",
        "sodium molybdate", "sodium tungstate", "sodium vanadate", "ammonium metavanadate",
        "potassium dichromate", "potassium chromate", "potassium permanganate", "sodium chlorate",
        "potassium chlorate", "potassium perchlorate", "sodium perchlorate", "sodium bromate",
        "potassium bromate", "potassium iodate", "sodium periodate", "potassium ferrocyanide",
        "sodium nitroprusside", "ammonium iron(iii) sulfate", "ferrocene", "nickelocene",
        "cobaltocene", "copper phthalocyanine", "zinc phthalocyanine", "hemin",
        "aluminum acetylacetonate", "copper(ii) acetylacetonate", "iron(iii) acetylacetonate",
        "zinc acetylacetonate", "chromium(iii) acetylacetonate", "nickel(ii) acetylacetonate",
        "vanadyl acetylacetonate", "cobalt(ii) acetylacetonate", "manganese(iii) acetylacetonate",
        "zinc oxide", "tin(iv) oxide", "cerium(iv) oxide", "zirconium(iv) oxide",
        "chromium(iii) oxide", "cobalt(ii,iii) oxide", "nickel(ii) oxide", "manganese(iv) oxide",
        "tungsten(vi) oxide", "molybdenum(vi) oxide", "vanadium(v) oxide", "bismuth(iii) oxide",
        "lead(ii) oxide", "calcium oxide", "barium oxide", "strontium oxide", "aluminum hydroxide",
        "iron(iii) hydroxide", "zinc hydroxide", "copper(ii) hydroxide", "nickel(ii) hydroxide",
        "sodium silicate", "potassium silicate", "aluminum silicate", "magnesium silicate",
        "calcium silicate", "zirconium silicate", "sodium aluminate", "sodium stannate",
    ],
}

CONDENSED_OK_TERMS = (
    "solid",
    "liquid",
    "neat",
    "film",
    "kbr",
    "nujol",
    "mull",
    "atr",
    "pellet",
    "crystal",
    "melt",
    "solution",
    "amorphous",
    "paste",
    "glass",
    "condensed",
)
GAS_BAD_TERMS = ("gas", "vapor", "vapour", "no spectrum", "only scanned image")


def _build_interleaved_nist_candidates() -> list[tuple[str, str]]:
    """Interleave ``(family, name)`` pairs round-robin across functional & industrial families."""
    ordered: list[tuple[str, str]] = []
    seen: set[str] = set()
    family_items = [
        [(fam, name) for name in names]
        for fam, names in NIST_CANDIDATE_FAMILIES.items()
    ]
    for row in zip_longest(*family_items):
        for pair in row:
            if pair is None:
                continue
            fam, name = pair
            if name and name.lower() not in seen:
                seen.add(name.lower())
                ordered.append((fam, name))
    return ordered


def _stream_download(client: httpx.Client, url: str, dest: Path) -> Path:
    """Download ``url`` to ``dest`` atomically with streaming."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with client.stream("GET", url) as resp:
        resp.raise_for_status()
        with tmp.open("wb") as fh:
            for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                fh.write(chunk)
    tmp.replace(dest)
    return dest


def _extract_remote_zip_members(
    client: httpx.Client,
    zip_url: str,
    wanted_suffixes: tuple[str, ...],
    dest_dir: Path,
) -> list[str]:
    """Extract only needed files from a large remote ZIP using HTTP Range requests."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    probe = client.get(zip_url, headers={"Range": "bytes=0-0"})
    if probe.status_code != 206 or "content-range" not in probe.headers:
        raise RuntimeError(f"HTTP Range unsupported for {zip_url} (status={probe.status_code})")

    total_size = int(probe.headers["content-range"].split("/")[-1])
    tail_size = min(1024 * 1024, total_size)
    tail = client.get(
        zip_url, headers={"Range": f"bytes={total_size - tail_size}-{total_size - 1}"}
    ).content
    eocd_pos = tail.rfind(b"PK\x05\x06")
    if eocd_pos < 0:
        raise RuntimeError("ZIP End-of-Central-Directory signature not found")

    cd_size = int.from_bytes(tail[eocd_pos + 12 : eocd_pos + 16], "little")
    cd_offset = int.from_bytes(tail[eocd_pos + 16 : eocd_pos + 20], "little")
    cd = client.get(
        zip_url, headers={"Range": f"bytes={cd_offset}-{cd_offset + cd_size - 1}"}
    ).content

    entries: dict[str, tuple[int, int, int, int]] = {}
    pos = 0
    while pos + 46 <= len(cd):
        if cd[pos : pos + 4] != b"PK\x01\x02":
            break
        comp_method = int.from_bytes(cd[pos + 10 : pos + 12], "little")
        comp_sz = int.from_bytes(cd[pos + 20 : pos + 24], "little")
        uncomp_sz = int.from_bytes(cd[pos + 24 : pos + 28], "little")
        fn_len = int.from_bytes(cd[pos + 28 : pos + 30], "little")
        ex_len = int.from_bytes(cd[pos + 30 : pos + 32], "little")
        cm_len = int.from_bytes(cd[pos + 32 : pos + 34], "little")
        loc_off = int.from_bytes(cd[pos + 42 : pos + 46], "little")
        fn = cd[pos + 46 : pos + 46 + fn_len].decode("utf-8", errors="replace")
        entries[fn] = (comp_method, comp_sz, uncomp_sz, loc_off)
        pos += 46 + fn_len + ex_len + cm_len

    extracted: list[str] = []
    for member_name, (comp_method, comp_sz, _uncomp_sz, loc_off) in entries.items():
        if not any(member_name.lower().endswith(sfx.lower()) for sfx in wanted_suffixes):
            continue
        out_name = Path(member_name).name
        out_path = dest_dir / out_name
        if out_path.exists() and out_path.stat().st_size > 0:
            extracted.append(out_name)
            continue

        lh = client.get(zip_url, headers={"Range": f"bytes={loc_off}-{loc_off + 29}"}).content
        if lh[:4] != b"PK\x03\x04":
            raise RuntimeError(f"Invalid local header for {member_name}")
        l_fn_len = int.from_bytes(lh[26:28], "little")
        l_ex_len = int.from_bytes(lh[28:30], "little")
        data_start = loc_off + 30 + l_fn_len + l_ex_len
        data_end = data_start + comp_sz - 1

        tmp_path = out_path.with_suffix(out_path.suffix + ".part")
        if comp_method == 0:
            with client.stream(
                "GET", zip_url, headers={"Range": f"bytes={data_start}-{data_end}"}
            ) as resp:
                resp.raise_for_status()
                with tmp_path.open("wb") as fh:
                    for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                        fh.write(chunk)
        elif comp_method == 8:
            dec = zlib.decompressobj(-zlib.MAX_WBITS)
            with client.stream(
                "GET", zip_url, headers={"Range": f"bytes={data_start}-{data_end}"}
            ) as resp:
                resp.raise_for_status()
                with tmp_path.open("wb") as fh:
                    for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                        fh.write(dec.decompress(chunk))
                    fh.write(dec.flush())
        else:
            raise RuntimeError(f"Unsupported ZIP compression method {comp_method} for {member_name}")

        tmp_path.replace(out_path)
        extracted.append(out_name)

    return extracted


def _fetch_mnhn(client: httpx.Client, extra_dir: Path) -> dict[str, Any]:
    """Download MNHN Paris ATR-FTIR metadata + ``FTIR-ATR/**/*.dx`` from Zenodo 10658337."""
    mnhn_dir = extra_dir / "mnhn"
    dx_root = mnhn_dir / "dx"
    xlsx_dest = mnhn_dir / "Sample_informations.xlsx"
    dx_root.mkdir(parents=True, exist_ok=True)

    existing_dx = list(dx_root.rglob("*.dx"))
    if xlsx_dest.exists() and len(existing_dx) >= 500:
        return {
            "status": "ok_cached",
            "url": "https://zenodo.org/records/10658337",
            "n_dx": len(existing_dx),
        }

    meta = client.get("https://zenodo.org/api/records/10658337").json()
    zip_url = None
    xlsx_url = None
    for f_obj in meta.get("files", []):
        key = f_obj.get("key") or f_obj.get("name") or ""
        dl = f_obj.get("links", {}).get("self")
        if key.endswith(".xlsx") and dl:
            xlsx_url = dl
        elif key.endswith("dataset.zip") and dl:
            zip_url = dl

    if xlsx_url and not xlsx_dest.exists():
        _stream_download(client, xlsx_url, xlsx_dest)

    extracted = 0
    if zip_url:
        tmp_zip = mnhn_dir / "mnhn_dataset.zip"
        _stream_download(client, zip_url, tmp_zip)
        try:
            with zipfile.ZipFile(tmp_zip) as zf:
                for member in zf.namelist():
                    if member.startswith("FTIR-ATR/") and member.lower().endswith(".dx"):
                        rel = Path(member).relative_to("FTIR-ATR")
                        target = dx_root / rel
                        target.parent.mkdir(parents=True, exist_ok=True)
                        if not target.exists():
                            target.write_bytes(zf.read(member))
                        extracted += 1
        finally:
            if tmp_zip.exists():
                tmp_zip.unlink()

    return {
        "status": "ok",
        "url": "https://zenodo.org/records/10658337",
        "n_dx": len(list(dx_root.rglob("*.dx"))),
        "extracted_now": extracted,
    }


def _fetch_ftir_plastics(
    client: httpx.Client, extra_dir: Path, sample_per_polymer: int = 42
) -> dict[str, Any]:
    """Extract representative 4 cm^-1 industrial polymer CSVs from Zenodo 10736650."""
    plastics_dir = extra_dir / "ftir_plastics"
    plastics_dir.mkdir(parents=True, exist_ok=True)
    polymers = ("HDPE", "LDPE", "PET", "PP", "PS", "PVC")

    counts_existing = {
        pol: len(list((plastics_dir / pol).glob("*.csv")))
        for pol in polymers
        if (plastics_dir / pol).exists()
    }
    if len(counts_existing) == len(polymers) and all(c >= 35 for c in counts_existing.values()):
        return {
            "status": "ok_cached",
            "url": "https://zenodo.org/records/10736650",
            "counts": counts_existing,
        }

    zurl = "https://zenodo.org/api/records/10736650/files/FTIR-PLASTIC.zip/content"
    probe = client.get(zurl, headers={"Range": "bytes=0-0"})
    if probe.status_code != 206:
        raise RuntimeError(f"Range unsupported for Zenodo 10736650 ({probe.status_code})")

    total_size = int(probe.headers["content-range"].split("/")[-1])
    tail = client.get(zurl, headers={"Range": f"bytes={total_size - 65536}-{total_size - 1}"}).content
    eocd = tail.rfind(b"PK\x05\x06")
    cd_size = int.from_bytes(tail[eocd + 12 : eocd + 16], "little")
    cd_offset = int.from_bytes(tail[eocd + 16 : eocd + 20], "little")
    cd = client.get(zurl, headers={"Range": f"bytes={cd_offset}-{cd_offset + cd_size - 1}"}).content

    inner_locations: dict[str, tuple[int, int, int]] = {}
    pos = 0
    while pos + 46 <= len(cd):
        if cd[pos : pos + 4] != b"PK\x01\x02":
            break
        cm = int.from_bytes(cd[pos + 10 : pos + 12], "little")
        cs = int.from_bytes(cd[pos + 20 : pos + 24], "little")
        fl = int.from_bytes(cd[pos + 28 : pos + 30], "little")
        el = int.from_bytes(cd[pos + 30 : pos + 32], "little")
        cl = int.from_bytes(cd[pos + 32 : pos + 34], "little")
        lo = int.from_bytes(cd[pos + 42 : pos + 46], "little")
        fn = cd[pos + 46 : pos + 46 + fl].decode("utf-8", errors="replace")
        for pol in polymers:
            if fn == f"FTIR-PLASTIC-c4/{pol}_c4.zip":
                inner_locations[pol] = (cm, cs, lo)
        pos += 46 + fl + el + cl

    counts: dict[str, int] = {}
    for pol in polymers:
        pol_dir = plastics_dir / pol
        pol_dir.mkdir(parents=True, exist_ok=True)
        existing = list(pol_dir.glob("*.csv"))
        if len(existing) >= 35:
            counts[pol] = len(existing)
            continue
        if pol not in inner_locations:
            counts[pol] = 0
            continue

        cm, cs, lo = inner_locations[pol]
        if cm != 0:
            raise RuntimeError(f"Expected stored inner zip for {pol}, got method={cm}")
        lh = client.get(zurl, headers={"Range": f"bytes={lo}-{lo + 29}"}).content
        ds = lo + 30 + int.from_bytes(lh[26:28], "little") + int.from_bytes(lh[28:30], "little")
        inner_bytes = client.get(zurl, headers={"Range": f"bytes={ds}-{ds + cs - 1}"}).content
        with zipfile.ZipFile(io.BytesIO(inner_bytes)) as izf:
            csv_names = sorted(m for m in izf.namelist() if m.lower().endswith(".csv"))
            indices = np.linspace(0, len(csv_names) - 1, min(sample_per_polymer, len(csv_names)), dtype=int)
            for idx in indices.tolist():
                member = csv_names[idx]
                out_file = pol_dir / Path(member).name
                if not out_file.exists():
                    out_file.write_bytes(izf.read(member))
        counts[pol] = len(list(pol_dir.glob("*.csv")))

    return {
        "status": "ok",
        "url": "https://zenodo.org/records/10736650",
        "counts": counts,
        "total_csv": sum(counts.values()),
    }


def _fetch_qib_chemometrics(client: httpx.Client, extra_dir: Path) -> dict[str, Any]:
    """Download CC0-1.0 ATR-FTIR datasets from QIBChemometrics on GitHub."""
    qib_dir = extra_dir / "qib_chemometrics"
    qib_dir.mkdir(parents=True, exist_ok=True)
    targets = {
        "FTIR_Library_Descriptions.csv": "https://raw.githubusercontent.com/QIBChemometrics/FTIR-food-library/master/FTIR_Library_Descriptions.csv",
        "FTIR_Library_Spectra.csv": "https://raw.githubusercontent.com/QIBChemometrics/FTIR-food-library/master/FTIR_Library_Spectra.csv",
        "FTIR_Spectra_olive_oils.csv": "https://raw.githubusercontent.com/QIBChemometrics/FTIR-Spectra-Olive-Oils/master/FTIR_Spectra_olive_oils.csv",
        "Wine_FTIR_Triplicate_Spectra.csv": "https://raw.githubusercontent.com/QIBChemometrics/Wine_Cabernet_Shiraz_FTIR/master/Wine_FTIR_Triplicate_Spectra.csv",
    }
    saved: list[str] = []
    for fname, url in targets.items():
        dest = qib_dir / fname
        if dest.exists() and dest.stat().st_size > 0:
            saved.append(fname)
            continue
        resp = client.get(url)
        if resp.status_code == 404:
            resp = client.get(url.replace("/master/", "/main/"))
        resp.raise_for_status()
        dest.write_bytes(resp.content)
        saved.append(fname)

    return {
        "status": "ok",
        "url": "https://github.com/QIBChemometrics",
        "files": saved,
    }


def _score_nist_condensed_text(ctx: str) -> int | None:
    """Return preference score for a NIST IR entry HTML snippet, or None if gas/invalid."""
    low = ctx.lower()
    if any(bad in low for bad in GAS_BAD_TERMS):
        return None
    if not any(ok in low for ok in CONDENSED_OK_TERMS):
        return None

    score = 20
    if "bruker" in low or "ftir" in low:
        score += 90
    if any(t in low for t in ("solid", "liquid", "neat", "film", "kbr", "atr", "pellet", "crystal", "melt")):
        score += 55
    if "split mull" in low:
        score -= 10
    elif "mull" in low or "nujol" in low:
        score -= 30
    if "solution" in low or "ccl4" in low or "cs2" in low:
        score -= 40
    return score


def _is_valid_condensed_nist_jcamp(text: str) -> tuple[bool, str, str]:
    """Validate that a NIST JCAMP-DX is strictly condensed phase and covers ATR mid-IR."""
    state = ""
    for line in text.splitlines()[:50]:
        if line.upper().startswith("##STATE="):
            state = line.split("=", 1)[1].strip()
            break
    state_low = state.lower()
    if not state_low:
        return False, "", "missing_state"
    if any(bad in state_low for bad in GAS_BAD_TERMS):
        return False, state, "gas_or_vapor"
    if not any(ok in state_low for ok in CONDENSED_OK_TERMS):
        return False, state, "not_condensed"

    try:
        header, wn, vals = _parse_jcamp_affn_text(text, "nist_probe")
    except Exception as exc:
        return False, state, f"parse_err:{type(exc).__name__}"

    if len(wn) < 100 or float(np.ptp(vals)) < 1e-4:
        return False, state, "too_few_or_flat"
    if float(wn.min()) > 675.0 or float(wn.max()) < 3750.0:
        return False, state, f"narrow_range_{wn.min():.0f}_{wn.max():.0f}"
    if np.isnan(wn).any() or np.isnan(vals).any():
        return False, state, "nan_values"
    return True, state, f"ok ({header.get('YUNITS', '')})"


def _nist_get_with_backoff(
    client: httpx.Client, url: str, delay_sec: float = 0.65
) -> httpx.Response | None:
    """Politely fetch a NIST WebBook URL with automatic HTTP 429 cooldown & retry."""
    for attempt in range(3):
        time.sleep(delay_sec)
        resp = client.get(url)
        if resp.status_code == 429 or "too many requests" in resp.text[:400].lower():
            cooldown = 16.0 * (attempt + 1)
            time.sleep(cooldown)
            continue
        return resp
    return None


def _fetch_nist_condensed(
    client: httpx.Client,
    extra_dir: Path,
    target_valid: int = 480,
    delay_sec: float = 0.50,
    max_seconds: float = 480.0,
) -> dict[str, Any]:
    """Politely fetch & cache condensed-phase NIST WebBook JCAMP-DX spectra with time budget."""
    nist_dir = extra_dir / "nist_ir"
    nist_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = nist_dir / "nist_manifest.json"
    start_ts = time.monotonic()

    manifest: dict[str, dict[str, Any]] = {}
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            manifest = {}

    name_to_family = {
        nm.lower(): fam
        for fam, names in NIST_CANDIDATE_FAMILIES.items()
        for nm in names
    }
    for k_entry, val_entry in manifest.items():
        if "family" not in val_entry and k_entry in name_to_family:
            val_entry["family"] = name_to_family[k_entry]

    valid_records = {
        k: v
        for k, v in manifest.items()
        if v.get("status") == "ok" and v.get("file") and (nist_dir / v["file"]).exists()
    }
    candidates = _build_interleaved_nist_candidates()
    pending_candidates = [
        (fam, name)
        for fam, name in candidates
        if not (
            manifest.get(name.lower(), {}).get("status") in {"ok", "no_condensed_ir", "jcamp_rejected"}
        )
    ]
    if len(valid_records) >= target_valid or not pending_candidates:
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        return {
            "status": "ok_cached",
            "url": "https://webbook.nist.gov/chemistry/",
            "n_valid": len(valid_records),
            "n_checked": len(manifest),
        }

    seen_cas = {v["cas_id"] for v in valid_records.values() if v.get("cas_id")}
    link_re = re.compile(
        r'ID=(C\d+)(?:&amp;|&)Units=SI(?:&amp;|&)Type=IR-SPEC(?:&amp;|&)Index=(\d+)',
        re.I,
    )
    budget_reached = False

    for idx_c, (family_name, name) in enumerate(pending_candidates):
        if len(valid_records) >= target_valid:
            break
        if (time.monotonic() - start_ts) >= max_seconds:
            budget_reached = True
            break
        key = name.lower()

        try:
            q = urllib.parse.quote_plus(name)
            resp = _nist_get_with_backoff(
                client,
                f"https://webbook.nist.gov/cgi/cbook.cgi?Name={q}&Units=SI&Mask=80",
                delay_sec=delay_sec,
            )
            if resp is None or resp.status_code != 200:
                continue
            html = resp.text
        except Exception:
            continue

        title_m = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
        page_title = re.sub(r"\s+", " ", title_m.group(1)).strip() if title_m else name

        scored_hits: list[tuple[int, str, str]] = []
        for li in re.findall(r"<li[^>]*>.*?</li>", html, re.I | re.S):
            if "Type=IR-SPEC" not in li:
                continue
            clean_txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", li)).strip()
            score = _score_nist_condensed_text(clean_txt)
            if score is None:
                continue
            for cas_id, spec_idx in link_re.findall(li):
                if cas_id in seen_cas:
                    continue
                scored_hits.append((score, cas_id, spec_idx))

        if not scored_hits:
            manifest[key] = {"status": "no_condensed_ir", "name": name, "family": family_name, "title": page_title}
            continue

        scored_hits.sort(key=lambda t: t[0], reverse=True)
        chosen: dict[str, Any] | None = None
        saw_rate_limit = False
        for _score, cas_id, spec_idx in scored_hits[:2]:
            if (time.monotonic() - start_ts) >= max_seconds:
                budget_reached = True
                break
            try:
                jr = _nist_get_with_backoff(
                    client,
                    f"https://webbook.nist.gov/cgi/cbook.cgi?JCAMP={cas_id}&Index={spec_idx}&Type=IR",
                    delay_sec=delay_sec,
                )
                if jr is None:
                    saw_rate_limit = True
                    continue
                if jr.status_code != 200 or "##XYDATA=" not in jr.text:
                    continue
                ok, state_str, reason = _is_valid_condensed_nist_jcamp(jr.text)
                if not ok:
                    continue
                slug = re.sub(r"[^A-Za-z0-9]+", "_", page_title).strip("_")[:48] or cas_id
                fname = f"{cas_id}__{slug}.jdx"
                (nist_dir / fname).write_text(jr.text, encoding="utf-8")
                seen_cas.add(cas_id)
                chosen = {
                    "status": "ok",
                    "name": name,
                    "family": family_name,
                    "title": page_title,
                    "cas_id": cas_id,
                    "index": spec_idx,
                    "state": state_str,
                    "note": reason,
                    "file": fname,
                }
                valid_records[key] = chosen
                break
            except Exception:
                continue

        if chosen is not None:
            manifest[key] = chosen
        elif not saw_rate_limit and not budget_reached:
            manifest[key] = {"status": "jcamp_rejected", "name": name, "family": family_name, "title": page_title}

        if (idx_c + 1) % 10 == 0:
            manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "status": "ok_partial_budget" if budget_reached else "ok",
        "url": "https://webbook.nist.gov/chemistry/",
        "n_valid": len(valid_records),
        "n_checked": len(manifest),
        "elapsed_sec": round(time.monotonic() - start_ts, 1),
    }


def _fetch_fastex_kcl(client: httpx.Client, extra_dir: Path) -> dict[str, Any]:
    """Download FasTEX-KCL textile/fiber ATR-FTIR CSV library from GitHub."""
    fx_dir = extra_dir / "fastex_kcl"
    fx_dir.mkdir(parents=True, exist_ok=True)
    existing = sorted(p.name for p in fx_dir.glob("*.csv") if p.stat().st_size > 0)
    if len(existing) >= 100:
        return {
            "status": "ok_cached",
            "url": "https://github.com/reeha-parkar/FasTEX-KCL",
            "n_csv": len(existing),
        }

    zip_url = "https://github.com/reeha-parkar/FasTEX-KCL/archive/refs/heads/main.zip"
    tmp_zip = fx_dir / "fastex_kcl_main.zip"
    _stream_download(client, zip_url, tmp_zip)
    extracted = 0
    try:
        with zipfile.ZipFile(tmp_zip) as zf:
            for member in zf.namelist():
                norm = member.replace("\\", "/")
                if "/raw_csv_data/" in norm and norm.lower().endswith(".csv"):
                    out_name = Path(norm).name
                    if not out_name:
                        continue
                    dest = fx_dir / out_name
                    if not dest.exists():
                        dest.write_bytes(zf.read(member))
                    extracted += 1
    finally:
        if tmp_zip.exists():
            tmp_zip.unlink()

    return {
        "status": "ok",
        "url": "https://github.com/reeha-parkar/FasTEX-KCL",
        "n_csv": len(list(fx_dir.glob("*.csv"))),
        "extracted_now": extracted,
    }


def fetch_all_extra_libraries(
    project_root: Path | None = None,
    nist_target: int = 850,
    nist_max_seconds: float = 600.0,
) -> dict[str, Any]:
    """Download or check all open-access ATR-FTIR / condensed-IR libraries cleanly."""
    root = project_root or get_project_root()
    extra_dir = root / "data" / "raw" / "open" / "extra"
    extra_dir.mkdir(parents=True, exist_ok=True)

    report: dict[str, Any] = {"datasets": {}}
    client = httpx.Client(timeout=120.0, follow_redirects=True, headers={"User-Agent": USER_AGENT})

    try:
        # 1. SWGDRUG IR Library (skip if already downloaded)
        swg_dir = extra_dir / "swgdrug"
        swg_dir.mkdir(parents=True, exist_ok=True)
        existing_swg = sorted(p.name for p in swg_dir.glob("JCAMP*.zip") if p.stat().st_size > 0)
        if existing_swg:
            report["datasets"]["swgdrug"] = {
                "status": "ok_cached",
                "url": "https://www.swgdrug.org/ir.htm",
                "files": sorted(p.name for p in swg_dir.iterdir() if p.is_file()),
            }
        else:
            try:
                html = client.get("https://www.swgdrug.org/ir.htm").text
                jcamp_match = re.search(r'href=["\']([^"\']*JCAMP[^"\']*\.zip)["\']', html, re.I)
                jcamp_rel = jcamp_match.group(1) if jcamp_match else "IR/JCAMP_051524.zip"
                jcamp_url = (
                    jcamp_rel
                    if jcamp_rel.startswith("http")
                    else f"https://www.swgdrug.org/{jcamp_rel.lstrip('/')}"
                )
                jcamp_zip = swg_dir / Path(jcamp_url).name
                _stream_download(client, jcamp_url, jcamp_zip)

                xlsx_match = re.search(r'href=["\']([^"\']*Compound[^"\']*\.xlsx)["\']', html, re.I)
                if xlsx_match:
                    xlsx_rel = xlsx_match.group(1).replace(" ", "%20")
                    xlsx_url = (
                        xlsx_rel
                        if xlsx_rel.startswith("http")
                        else f"https://www.swgdrug.org/{xlsx_rel.lstrip('/')}"
                    )
                    xlsx_dest = swg_dir / "FTIR_Library_Compound_List_051524.xlsx"
                    _stream_download(client, xlsx_url, xlsx_dest)

                report["datasets"]["swgdrug"] = {
                    "status": "ok",
                    "url": "https://www.swgdrug.org/ir.htm",
                    "files": sorted(p.name for p in swg_dir.iterdir() if p.is_file()),
                }
            except Exception as exc:
                report["datasets"]["swgdrug"] = {
                    "status": "failed",
                    "url": "https://www.swgdrug.org/ir.htm",
                    "error": f"{type(exc).__name__}: {exc}",
                    "manual_dir": str(swg_dir),
                }

        # 2. FLOPP / FLOPP-e (Figshare 17070059)
        flopp_dir = extra_dir / "flopp"
        flopp_dir.mkdir(parents=True, exist_ok=True)
        existing_flopp = sorted(p.name for p in flopp_dir.glob("*.zip") if p.stat().st_size > 0)
        if existing_flopp:
            report["datasets"]["flopp"] = {
                "status": "ok_cached",
                "url": "https://acs.figshare.com/articles/dataset/17070059",
                "files": existing_flopp,
            }
        else:
            try:
                art = client.get("https://api.figshare.com/v2/articles/17070059").json()
                downloaded_flopp = []
                for f_obj in art.get("files", []):
                    fname = f_obj.get("name", "")
                    dl_url = f_obj.get("download_url", "")
                    if not fname or not dl_url:
                        continue
                    dest = flopp_dir / fname
                    _stream_download(client, dl_url, dest)
                    downloaded_flopp.append(fname)
                report["datasets"]["flopp"] = {
                    "status": "ok",
                    "url": "https://acs.figshare.com/articles/dataset/17070059",
                    "files": downloaded_flopp,
                }
            except Exception as exc:
                report["datasets"]["flopp"] = {
                    "status": "failed",
                    "url": "https://acs.figshare.com/articles/dataset/17070059",
                    "error": f"{type(exc).__name__}: {exc}",
                    "manual_dir": str(flopp_dir),
                }

        # 3. Open Specy / Primpke (Zenodo 7772572)
        os_dir = extra_dir / "openspecy"
        os_dir.mkdir(parents=True, exist_ok=True)
        if (os_dir / "spread_os.csv").exists() and (os_dir / "Metadata_raw.csv").exists():
            report["datasets"]["openspecy"] = {
                "status": "ok_cached",
                "url": "https://zenodo.org/records/7772572",
                "files": sorted(p.name for p in os_dir.iterdir() if p.is_file()),
            }
        else:
            try:
                z77 = client.get("https://zenodo.org/api/records/7772572").json()
                db_zip_url = None
                for f_obj in z77.get("files", []):
                    key = f_obj.get("key") or f_obj.get("name") or ""
                    dl = f_obj.get("links", {}).get("self")
                    if key == "databasedata.zip" and dl:
                        db_zip_url = dl
                if not db_zip_url:
                    db_zip_url = "https://zenodo.org/api/records/7772572/files/databasedata.zip/content"
                wanted = (
                    "spread_os.csv",
                    "Polymer_Material_Database_AWI_V2_Win.xlsx",
                    "polymer_metadata_2.csv",
                    "library_metadata.csv",
                    "classes_reference_2.csv",
                )
                extracted = _extract_remote_zip_members(client, db_zip_url, wanted, os_dir)
                report["datasets"]["openspecy"] = {
                    "status": "ok",
                    "url": "https://zenodo.org/records/7772572",
                    "files": extracted,
                }
            except Exception as exc:
                report["datasets"]["openspecy"] = {
                    "status": "failed",
                    "url": "https://zenodo.org/records/7772572",
                    "error": f"{type(exc).__name__}: {exc}",
                    "manual_dir": str(os_dir),
                }

        # 4. Latvian Herbal Medicines ATR-FTIR (Zenodo 16892975)
        herb_dir = extra_dir / "latvian_herbal"
        herb_dir.mkdir(parents=True, exist_ok=True)
        existing_herbal = [p.name for p in herb_dir.rglob("*.csv")]
        if existing_herbal:
            report["datasets"]["latvian_herbal"] = {
                "status": "ok_local",
                "url": "https://zenodo.org/records/16892975",
                "n_csv": len(existing_herbal),
            }
        else:
            report["datasets"]["latvian_herbal"] = {
                "status": "manual_required",
                "reason": "Zenodo 16892975 access_right=restricted",
                "url": "https://zenodo.org/records/16892975",
                "manual_dir": str(herb_dir),
            }

        # 5. MNHN Paris ATR-FTIR (Zenodo 10658337)
        try:
            report["datasets"]["mnhn"] = _fetch_mnhn(client, extra_dir)
        except Exception as exc:
            report["datasets"]["mnhn"] = {
                "status": "failed",
                "url": "https://zenodo.org/records/10658337",
                "error": f"{type(exc).__name__}: {exc}",
            }

        # 6. FTIR-Plastics (Zenodo 10736650 / 11176740)
        try:
            report["datasets"]["ftir_plastics"] = _fetch_ftir_plastics(client, extra_dir)
        except Exception as exc:
            report["datasets"]["ftir_plastics"] = {
                "status": "failed",
                "url": "https://zenodo.org/records/10736650",
                "error": f"{type(exc).__name__}: {exc}",
            }

        # 7. QIBChemometrics (GitHub CC0-1.0)
        try:
            report["datasets"]["qib_chemometrics"] = _fetch_qib_chemometrics(client, extra_dir)
        except Exception as exc:
            report["datasets"]["qib_chemometrics"] = {
                "status": "failed",
                "url": "https://github.com/QIBChemometrics",
                "error": f"{type(exc).__name__}: {exc}",
            }

        # 8. FasTEX-KCL Textile / Fiber ATR-FTIR (GitHub)
        try:
            report["datasets"]["fastex_kcl"] = _fetch_fastex_kcl(client, extra_dir)
        except Exception as exc:
            report["datasets"]["fastex_kcl"] = {
                "status": "failed",
                "url": "https://github.com/reeha-parkar/FasTEX-KCL",
                "error": f"{type(exc).__name__}: {exc}",
            }

        # 9. NIST Chemistry WebBook (Condensed Phase Only)
        try:
            report["datasets"]["nist_ir"] = _fetch_nist_condensed(
                client,
                extra_dir,
                target_valid=nist_target,
                max_seconds=nist_max_seconds,
            )
        except Exception as exc:
            report["datasets"]["nist_ir"] = {
                "status": "failed",
                "url": "https://webbook.nist.gov/chemistry/",
                "error": f"{type(exc).__name__}: {exc}",
            }
    finally:
        client.close()

    report_path = extra_dir / "fetch_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


if __name__ == "__main__":
    out = fetch_all_extra_libraries()
    print(json.dumps(out, indent=2, ensure_ascii=False))
