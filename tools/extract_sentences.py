#!/usr/bin/env python3
"""Extract learner-friendly sentences from Project Gutenberg texts.

Usage:
    python3 tools/extract_sentences.py --lang de --raw-dir raw/gutenberg --out tools/pools/de/lit2.jsonl
    python3 tools/extract_sentences.py --lang pt --raw-dir raw/gutenberg --out tools/pools/pt/lit2.jsonl \
        --lexicon tools/lexicon/pt.txt

Reads plain-text Gutenberg files named <id>.txt, strips the license boilerplate, splits
them into sentences, keeps simple self-contained ones, suggests a word to blank and writes
JSON lines for curation (see build_deck.py).

Books that already appear in a pool under tools/pools/<lang>/ are skipped, so adding a
book to SOURCES and re-running only extracts the new ones (pass --books to choose).
Card ids are <lang>-<book id>-<n>, counted per book, and must never change once published.

Spelling: German is modernised through the frequency list (daß -> dass, Thür -> Tür);
Portuguese through tools/pt_modernise.py (--lexicon); Spanish by fixed rules for the
pre-1952 accents (fué, dió, á). With --require-known, a sentence is dropped if any ordinary
word is missing from tools/lexicon/<lang>.txt, which weeds out archaic spellings and OCR
errors in languages without a moderniser.
"""
import argparse
import collections
import json
import math
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from textutil import (ROOT, WORD, tokens, split_sentences, clean, starts_properly, blankable_part,
                      load_ranks, difficulty)

# Gutenberg id -> (author, title, year, character names to never blank)
SOURCES = {
    "de": {
        "22367": ("Franz Kafka", "Die Verwandlung", 1915,
                  "Gregor Samsa Grete Prokurist"),
        "69327": ("Franz Kafka", "Der Prozess", 1925,
                  "Josef Bürstner Grubach Huld Leni Block Titorelli Kaminer Kullich Rabensteiner Elsa Franz Willem"),
        "74008": ("Theodor Storm", "Der Schimmelreiter", 1888,
                  "Hauke Haien Elke Volkerts Tede Ole Peters Wienke Ann Grete Trin Jans Carsten Iven Manners Jewe"),
        "6651": ("Theodor Storm", "Immensee", 1849,
                 "Reinhard Elisabeth Erich Werner"),
        "5323": ("Theodor Fontane", "Effi Briest", 1895,
                 "Effi Briest Innstetten Geert Luise Hulda Bertha Hertha Roswitha Johanna Crampas Gieshübler Kessin Hohen-Cremmen Cremmen Annie Wüllersdorf Niemeyer Dagobert Sidonie Grasenabb Rummschüttel Trippelli Friedrich Kruse Rollo"),
        "2407": ("Johann Wolfgang von Goethe", "Die Leiden des jungen Werther", 1774,
                 "Werther Lotte Lotten Albert Wilhelm Wahlheim"),
        "2408": ("Johann Wolfgang von Goethe", "Die Leiden des jungen Werther", 1774,
                 "Werther Lotte Lotten Albert Wilhelm Wahlheim Ossian"),
        "23313": ("Thomas Mann", "Tonio Kröger", 1903,
                  "Tonio Kröger Hans Hansen Ingeborg Inge Holm Lisaweta Iwanowna Knaak Magdalena Vermehren Erwin Jimmerthal Aalsgaard"),
        "29376": ("Gerhart Hauptmann", "Bahnwärter Thiel", 1888,
                  "Thiel Lene Minna Tobias Tobiaschen Schön-Schornstein Neu-Zittau"),
        "28042": ("Gottfried Keller", "Die Leute von Seldwyla", 1874,
                  "Strapinski Wenzel Nettchen Seldwyla Goldach Melchior Böhni Pankraz Dietegen Küngolt Jukundus Justine Züs Bünzlin Jobst Fridolin Dietrich Regine Viggi Störteler Gritli Wilhelm"),
        "35312": ("Joseph von Eichendorff", "Aus dem Leben eines Taugenichts", 1826,
                  "Leonhard Guido Flora Aurelie Rosette"),
        "77905": ("Brüder Grimm", "Kinder- und Hausmärchen", 1812,
                  "Hänsel Gretel Rapunzel Rumpelstilzchen Aschenputtel Dornröschen Schneewittchen Rotkäppchen Hans Grethel Kürdchen Hänschen Frieder Katherlieschen Elsie Elsa Dummling Jorinde Joringel Allerleirauh Fundevogel Lenchen Sneewittchen"),
        # Added December 2026.
        "7500": ("Johanna Spyri", "Heidis Lehr- und Wanderjahre", 1880,
                 "Heidi Peter Öhi Alm-Öhi Dete Barbel Klara Clara Sesemann Rottenmeier Sebastian Tinette Johann Dörfli Maienfeld Brigitte Schwänli Bärli Adelheid"),
        "7512": ("Johanna Spyri", "Heidi kann brauchen, was es gelernt hat", 1881,
                 "Heidi Peter Öhi Alm-Öhi Klara Clara Sesemann Rottenmeier Sebastian Dörfli Maienfeld Brigitte Schwänli Bärli Adelheid Classen"),
        "9860": ("Johanna Spyri", "Moni der Geißbub", 1886,
                 "Moni Paula Fideris Jörgli Mäggerli Schwänli"),
        "12108": ("Thomas Mann", "Der Tod in Venedig", 1912,
                  "Aschenbach Gustav Tadzio Tadziu Jaschu Lido"),
        "36766": ("Thomas Mann", "Der kleine Herr Friedemann", 1898,
                  "Friedemann Johannes Gerda Rinnlingen Henriette Friederike Pfiffi Stephens Hagenström"),
        "34811": ("Thomas Mann", "Buddenbrooks", 1901,
                  "Buddenbrook Buddenbrooks Thomas Tom Tony Toni Antonie Christian Clara Hanno Johann Jean Bethsy Gerda Grünlich Permaneder Ida Jungmann Hagenström Sesemi Weichbrodt Kai Mölln Morten Schwarzkopf Kröger Gotthold Erika Weinschenk Klothilde Thilda Lebrecht Justus Pfühl Gosch Kistenmaker"),
        "35264": ("Heinrich Mann", "Professor Unrat", 1905,
                  "Unrat Raat Rosa Fröhlich Lohmann Kieselack Ertzum"),
        "38126": ("Heinrich Mann", "Der Untertan", 1914,
                  "Diederich Heßling Hessling Netzig Agnes Göbel Buck Guste Daimchen Wiebel Jadassohn Napoleon Fischer Lauer Kühlemann Wulckow Magda Emmi Mahlmann Sötbier"),
        "21593": ("Franz Kafka", "Das Urteil", 1913, "Georg Bendemann Frieda Brandenfeld"),
        "21989": ("Franz Kafka", "Ein Landarzt", 1918, "Rosa"),
        "16304": ("Franz Kafka", "Der Heizer", 1913, "Karl Roßmann Rossmann Schubal Jakob Line"),
        "25791": ("Franz Kafka", "In der Strafkolonie", 1919, ""),
        "18148": ("Arthur Schnitzler", "Casanovas Heimfahrt", 1918,
                  "Casanova Olivo Amalia Marcolina Lorenzi Teresina Mantua Bragadino Venedig Lorenzis"),
        "17142": ("Arthur Schnitzler", "Die griechische Tänzerin", 1905, "Mathilde Samodeschki"),
        "24173": ("Stefan Zweig", "Brennendes Geheimnis", 1911, "Edgar Semmering"),
        "57850": ("Stefan Zweig", "Amok", 1922, ""),
        "46184": ("Theodor Fontane", "Frau Jenny Treibel", 1892,
                  "Jenny Treibel Treibels Corinna Schmidt Leopold Marcell Wedderkopp Helene Vogelsang Krola Distelkamp Schmolke Hildegard Munk Nelson Honig Puttkamer Felgentreu"),
        "53628": ("Theodor Fontane", "Der Stechlin", 1898,
                  "Stechlin Dubslav Woldemar Melusine Armgard Barby Czako Rex Lorenzen Adelheid Engelke Krippenstapel Gundermann Koseleger Uncke Globsow Torgelow Katzler Ghiberti"),
        "26686": ("Theodor Fontane", "Unterm Birnbaum", 1885,
                  "Hradscheck Ursel Abel Szulski Jeschke Tschechin Kunicke Mietzel Geelhaar Eccelius Ede Quaas Woytasch"),
        "34717": ("Robert Musil", "Die Verwirrungen des Zöglings Törleß", 1906,
                  "Törleß Törless Basini Reiting Beineberg Božena Bozena"),
        "38402": ("Rainer Maria Rilke", "Geschichten vom lieben Gott", 1900, "Ewald Baum"),
        "8919": ("Theodor Storm", "Pole Poppenspäler", 1874,
                 "Paul Paulsen Lisei Tendler Kasperl Joseph Pole"),
        "8923": ("Theodor Storm", "Die Regentrude", 1864,
                 "Maren Andrees Wiesenbauer Stine Eckeneckepenn Regentrude"),
        "44489": ("Bernhard Kellermann", "Der Tunnel", 1913,
                  "Mac Allan Maud Hobby Lloyd Ethel Woolf Strom Edison Bermuda"),
    },
    "pt": {
        "55752": ("Machado de Assis", "Dom Casmurro", 1899,
                  "Bentinho Bento Capitu Capitú Capitolina Escobar Sancha Sanchinha José Dias Pádua Padua Glória Gloria Justina Cosme Ezequiel Santiago Manduca Cabral Gurgel Matacavalos"),
        "54829": ("Machado de Assis", "Memórias Póstumas de Brás Cubas", 1881,
                  "Brás Braz Cubas Virgília Virgilia Marcela Quincas Borba Lobo Neves Eugênia Eugenia Sabina Cotrim Damasceno Vilaça Villaça Prudêncio Prudencio Dutra Tijuca Loló Nhã"),
        "55682": ("Machado de Assis", "Quincas Borba", 1891,
                  "Rubião Sofia Sophia Palha Cristiano Christiano Carlos Maria Camacho Freitas Teófilo Theophilo Benedita Quincas Borba Barbacena Tonica Siqueira Fernanda"),
        "40409": ("Eça de Queirós", "Os Maias", 1888,
                  "Carlos Afonso Affonso Maia Ega Eduarda Cruges Alencar Craft Dâmaso Damaso Gouvarinho Eusebiozinho Vilaça Villaça Castro Gomes Ramalhete Steinbroken Taveira Pedro Monforte Sequeira Cohen Raquel Rachel Vilaça Teles Telles"),
        "18220": ("Eça de Queirós", "A Cidade e as Serras", 1901,
                  "Jacinto Jacintho Zé Fernandes Tormes Grilo Melchior Joaninha Silvério Silverio Sanches Dorotéia Dorothea Guimarães"),
        "31971": ("Eça de Queirós", "O Crime do Padre Amaro", 1875,
                  "Amaro Amélia Amelia Joaneira Natário Natario Dias Libaninho Cónego Conego Eduardo Leiria Silvério Silverio Totó Gertrudes Ferrão Brito Gonçalves Ruça Dionísia Dionisia Agostinho Saavedra Godinho Nunes"),
        "16425": ("Camilo Castelo Branco", "Amor de Perdição", 1862,
                  "Simão Botelho Teresa Tereza Thereza Albuquerque Mariana Marianna Baltasar Balthazar Coutinho Domingos Rita João Cruz Viseu Vizeu Monchique"),
        "69187": ("Aluísio Azevedo", "O Cortiço", 1890,
                  "João Romão Bertoleza Miranda Estela Estella Zulmira Jerônimo Jeronymo Piedade Rita Baiana Bahiana Firmo Pombinha Botelho Léonie Augusta Alexandre Bruno Leocádia Leocadia Henrique Albino Nenen Machona Isaura Dona Paula Libório Liborio"),
        "24401": ("Almeida Garrett", "Viagens na Minha Terra", 1846,
                  "Carlos Joaninha Dinis Diniz Santarém Santarem Georgina Azambuja Cartaxo Francisca"),
        "33056": ("Machado de Assis", "Histórias sem Data", 1884,
                  "Romão Xavier Inácio Ignacio Maria Benedita Clara Camilo Camillo Diogo Adelaide Cesária Cesaria Venancinha Fortunato Garcia Luís Luiz Alves Vieira"),
        "16384": ("Eça de Queirós", "O Mandarim", 1880,
                  "Teodoro Theodoro Chin-Fu Camilloff Pequim Tien-Hó Macau Sá-Tó"),
        # Added December 2026.
        "53101": ("Machado de Assis", "A Mão e a Luva", 1874,
                  "Guiomar Estêvão Estevão Luís Luiz Alves Jorge Oswald Baronesa"),
        "55797": ("Machado de Assis", "Memorial de Aires", 1908,
                  "Aires Ayres Fidélia Fidelia Tristão Tristao Aguiar Carmo Rita Noronha Osório Osorio Santa-Pia"),
        "56737": ("Machado de Assis", "Esaú e Jacó", 1904,
                  "Pedro Paulo Natividade Santos Flora Aires Ayres Batista Baptista Cláudia Claudia Perpétua Perpetua Nóbrega Nobrega Plácido Placido Esaú Jacó Jacob"),
        "57001": ("Machado de Assis", "Papéis Avulsos", 1882,
                  "Simão Bacamarte Itaguaí Itaguahy Crispim Soares Evarista Porfírio Porphyrio Jacobina Lobo"),
        "67162": ("Machado de Assis", "Helena", 1876,
                  "Helena Estácio Estacio Úrsula Ursula Camargo Eugênia Eugenia Mendonça Salvador Melchior Vale Valle Andaraí"),
        "17515": ("Eça de Queirós", "A Relíquia", 1887,
                  "Teodorico Theodorico Raposo Raposão Patrocínio Patrocinio Topsius Adélia Adelia Godinho Casimiro Negrão Pinheiro Margaride Vicência Jesus"),
        "23145": ("Eça de Queirós", "A Ilustre Casa de Ramires", 1900,
                  "Gonçalo Ramires Gracinha Barrolo Castanheiro Bento Titó Videirinha Gouveia Cavaleiro Rosa Tructesindo Santa Ireneia Oliveira"),
        "42942": ("Eça de Queirós", "O Primo Basílio", 1878,
                  "Basílio Basilio Bazilio Luísa Luiza Jorge Juliana Joana Sebastião Leopoldina Acácio Accacio Julião Ernestinho Paula Felicidade Castro"),
        "31347": ("Eça de Queirós", "Contos", 1902,
                  "José Matias Genebro Macário Macario Vilaça Adelaide Gaspar Fradique"),
        "16428": ("Júlio Dinis", "Os Fidalgos da Casa Mourisca", 1871,
                  "Jorge Maurício Mauricio Luís Luiz Berta Bertha Tomé Thomé Ana Gabriela Januário Januario Clemente Mourisca Herdade"),
        "29120": ("Júlio Dinis", "A Morgadinha dos Canaviais", 1868,
                  "Henrique Madalena Magdalena Cristina Christina Augusto Ermelinda Ângelo Angelo Vicente Canaviais Cannaviaes Seabra Joana Alvapenha"),
        "67535": ("Lima Barreto", "Triste Fim de Policarpo Quaresma", 1915,
                  "Policarpo Polycarpo Quaresma Ricardo Coração Olga Adelaide Coleoni Genelício Albernaz Ismênia Ismenia Cavalcânti Floriano Anastácio Felizardo"),
        "44540": ("José de Alencar", "Cinco Minutos", 1856, "Carlota"),
        "68635": ("Visconde de Taunay", "Inocência", 1872,
                  "Inocência Innocencia Cirino Pereira Meyer Manecão Tico Juca Garcia Antônio Antonio Martinho"),
    },
    # Added December 2026. Authors who died before 1946.
    "fr": {
        "10746": ("Guy de Maupassant", "Boule de suif", 1880, "Boule Suif Loiseau Carré-Lamadon Bréville Cornudet Follenvie"),
        "11131": ("Guy de Maupassant", "Pierre et Jean", 1888, "Pierre Jean Roland Rosémilly Marowsko Beausire Louise Joséphine"),
        "14790": ("Guy de Maupassant", "Contes du jour et de la nuit", 1885, "Hautot Césaire Lebrument Renardet"),
        "14155": ("Gustave Flaubert", "Madame Bovary", 1857, "Emma Bovary Charles Homais Léon Rodolphe Lheureux Berthe Félicité Justin Lestiboudois Bournisien Yonville Rouault Binet Hippolyte Héloïse"),
        "12065": ("Gustave Flaubert", "Trois contes", 1877, "Félicité Aubain Loulou Victor Julien Hérodias Salomé Iaokanann Antipas Virginie Théodore"),
        "5711": ("Émile Zola", "Germinal", 1885, "Étienne Lantier Maheu Maheude Catherine Chaval Souvarine Rasseneur Hennebeau Grégoire Cécile Deneulin Zacharie Jeanlin Alzire Bonnemort Mouque Mouquette Négrel Voreux Montsou Pierron Levaque Dansaert"),
        "16852": ("Émile Zola", "Au Bonheur des Dames", 1883, "Denise Baudu Mouret Octave Bourdoncle Hutin Clara Pauline Deloche Bouthemont Vinçard Robineau Jouve Desforges Geneviève Colomban Pépé Jean Lhomme Favier Marguerite Bourras"),
        "800": ("Jules Verne", "Le Tour du monde en quatre-vingts jours", 1872, "Fogg Phileas Passepartout Fix Aouda Stuart Fallentin Ralph Flanagan Sullivan Proctor"),
        "4791": ("Jules Verne", "Voyage au centre de la Terre", 1864, "Axel Lidenbrock Hans Graüben Marthe Saknussemm Arne"),
        "13765": ("Gaston Leroux", "Le Mystère de la chambre jaune", 1907, "Rouletabille Sainclair Stangerson Mathilde Darzac Larsan Jacques Glandier Bernier Arthur Rance"),
        "32854": ("Maurice Leblanc", "Arsène Lupin, gentleman-cambrioleur", 1907, "Arsène Lupin Ganimard Nelly Underdown Cahorn Holmes Sherlock Imblevalle Tiberge"),
        "5781": ("Alain-Fournier", "Le Grand Meaulnes", 1913, "Meaulnes Augustin François Seurel Frantz Galais Yvonne Valentine Millie Jasmin Delouche Ganache Moucheboeuf"),
        "11770": ("Alphonse Daudet", "Lettres de mon moulin", 1869, "Seguin Blanquette Gaucher Cornille Balaguère Garrigou Mitaine Vivette Stéphanette Frédéri"),
        "13256": ("Alphonse Daudet", "Le Petit Chose", 1868, "Daniel Eyssette Jacques Pierrotte Camille Irma Borel Viot Roger Germane"),
        "4559": ("Jules Renard", "Poil de carotte", 1894, "Lepic Félix Ernestine Honorine Agathe Marcel Rémy Pierre Mathilde Violone"),
        "2650": ("Marcel Proust", "Du côté de chez Swann", 1913, "Swann Odette Françoise Combray Guermantes Verdurin Vinteuil Gilberte Legrandin Bloch Léonie Méséglise Forcheville Cottard Saniette Biche"),
        "16239": ("Prosper Mérimée", "Colomba", 1840, "Colomba Orso Nevil Lydia Barricini Chilina Brandolaccio Castriconi Saveria Pietranera"),
        "798": ("Stendhal", "Le Rouge et le Noir", 1830, "Julien Sorel Rênal Mathilde Mole Pirard Fouqué Valenod Chélan Derville Élisa Verrières Besançon Croisenois Altamira Korasoff"),
        "4785": ("Pierre Loti", "Pêcheur d'Islande", 1886, "Yann Gaud Sylvestre Moan Gaos Mével Ploubazlanec Paimpol Yvonne Marie"),
        "13951": ("Alexandre Dumas", "Les Trois Mousquetaires", 1844, "Athos Porthos Aramis Artagnan Tréville Richelieu Milady Rochefort Planchet Bonacieux Constance Buckingham Grimaud Mousqueton Bazin Winter Felton Ketty Jussac"),
        "34204": ("George Sand", "La Petite Fadette", 1849, "Fadette Fanchon Landry Sylvinet Barbeau Fadet Madelon Jeanet Cosse Bessonnière Priche"),
        "11049": ("Honoré de Balzac", "Eugénie Grandet", 1833, "Eugénie Grandet Nanon Charles Cruchot Bonfons Grassins Saumur Cornoiller"),
        "17489": ("Victor Hugo", "Les Misérables I: Fantine", 1862, "Fantine Cosette Valjean Javert Myriel Bienvenu Thénardier Madeleine Magloire Baptistine Tholomyès Fauchelevent Champmathieu Montreuil Petit-Gervais Favourite Zéphine Dahlia"),
        "15058": ("Comtesse de Ségur", "Les Malheurs de Sophie", 1858, "Sophie Paul Réan Camille Madeleine Fichini Lambert"),
        "4650": ("Voltaire", "Candide", 1759, "Candide Cunégonde Pangloss Martin Cacambo Thunder-ten-tronckh Paquette Giroflée Vanderdendur Pococurante"),
    },
    # Added December 2026. Authors who died before 1946 (Spain: life + 80 years).
    "es": {
        "17340": ("Benito Pérez Galdós", "Marianela", 1878, "Marianela Nela Pablo Teodoro Golfín Florentina Penáguilas Celipín Centeno Socartes Aldeacorba Sofía Carlos Choto"),
        "21831": ("Benito Pérez Galdós", "Misericordia", 1897, "Benina Benigna Almudena Mordejai Francisca Juliana Frasquito Ponte Obdulia Antoñito Romualdo Bernarda Polidura Petra Diega Pulido"),
        "16961": ("Benito Pérez Galdós", "Trafalgar", 1873, "Gabriel Alonso Marcial Rosita Malespina Paca Churruca Gravina Nelson Villeneuve Medio-hombre"),
        "15206": ("Benito Pérez Galdós", "Torquemada en la hoguera", 1889, "Torquemada Valentín Valentinito Rufina Bailón Isidora Tía Roma Martín"),
        "62361": ("Leopoldo Alas, Clarín", "El Señor y los demás son cuentos", 1893, "Juan Prieto Rosario Cobo"),
        "18005": ("Emilia Pardo Bazán", "Los pazos de Ulloa", 1886, "Julián Pedro Moscoso Ulloa Nucha Primitivo Sabel Perucho Marcelina Cebre Barbacana Trampeta Rita Manolita Carmen Gabriel Lamas"),
        "55514": ("Emilia Pardo Bazán", "Cuentos de amor", 1898, "Ramón Lucía Rosa"),
        "14944": ("Vicente Blasco Ibáñez", "La barraca", 1898, "Batiste Teresa Roseta Pimentó Tonet Batistet Pepeta Copa Barret Tomba Pascualet Bernat Bufanda"),
        "24536": ("Vicente Blasco Ibáñez", "Los cuatro jinetes del Apocalipsis", 1916, "Julio Desnoyers Madariaga Karl Hartrott Marcelo Margarita Laurier Chichí Argensola Tchernoff Luisa Elena René Otto Lacour"),
        "17223": ("Juan Valera", "Pepita Jiménez", 1874, "Pepita Jiménez Luis Vargas Pedro Antoñona Gumersindo Currito Genazahar Pepe"),
        "16484": ("Juan Valera", "Juanita la Larga", 1895, "Juanita Paco Juana Segura Villafría Inés Policarpo Antoñuelo"),
        "59154": ("Pedro Antonio de Alarcón", "El Niño de la Bola", 1880, "Manuel Venegas Soledad Caifás Trinidad Vitriolo Antonio Arregui Polo"),
        "67248": ("Pedro Antonio de Alarcón", "El clavo", 1853, "Felipe Zarco Gabriela Mercedes Joaquín"),
        "31013": ("Armando Palacio Valdés", "La hermana San Sulpicio", 1889, "Gloria Bermúdez Sanjurjo Ceferino Sulpicio Daniel Isidora Villa Eulalia Anguita Joaquina Paco"),
        "25777": ("Armando Palacio Valdés", "El idilio de un enfermo", 1884, "Andrés Heredia Rosa Tomás Nolo Manuel Clara Moscoso Lugo"),
        "49836": ("Miguel de Unamuno", "Niebla", 1914, "Augusto Pérez Eugenia Domingo Orfeo Víctor Rosario Liduvina Ermelinda Fermín Paulina Antolín Mauricio Domingo"),
        "44358": ("Miguel de Unamuno", "La tía Tula", 1921, "Tula Gertrudis Rosa Ramón Juana Manuel Ramoncito Rosita Elvira Caridad"),
        "44512": ("Miguel de Unamuno", "Abel Sánchez", 1917, "Joaquín Monegro Abel Sánchez Helena Antonia Abelín Joaquina"),
        "42440": ("Ramón del Valle-Inclán", "Sonata de primavera", 1904, "Bradomín Gaetani María Rosario Polonio Nelly Gaetano Margarita"),
        "13507": ("Horacio Quiroga", "Cuentos de amor de locura y de muerte", 1917, "Alicia Jordán María Josefina Benincasa Nébel Lidia Juan"),
        "21282": ("Ricardo Palma", "Tradiciones peruanas", 1872, "Lima Perú Pizarro Virrey"),
        "19898": ("José Martí", "La Edad de Oro", 1889, "Nené Bebé Raúl Pilar Bolívar Hidalgo Martín Meñique"),
        "2000": ("Miguel de Cervantes", "Don Quijote", 1605, "Quijote Sancho Panza Dulcinea Toboso Rocinante Mancha Sansón Carrasco Teresa Cide Hamete Benengeli Tosilos Dorotea Cardenio Luscinda Fernando Mambrino"),
        "23600": ("Fernán Caballero", "La gaviota", 1849, "Marisalada María Stein Pepe Vera Momo Alerta Rosa Ramón Fritz"),
        "65689": ("Leopoldo Lugones", "Las fuerzas extrañas", 1906, "Hermes Hassan Sufi"),
    },
    # Added December 2026. Authors who died before 1946; only editions in (near-)modern
    # orthography, since pre-Fabra spelling is hard to modernise reliably.
    "ca": {
        "17583": ("Prudenci Bertrana", "Els herois", 1920, "Quimet Carxofa Busqueta Cerdà"),
        "73408": ("Prudenci Bertrana", "Josafat", 1906, "Josafat Fineta Pepa"),
        "74541": ("Prudenci Bertrana", "Les ales d'Ernestina", 1921, "Ernestina"),
        "74649": ("Prudenci Bertrana", "El meu amic Pellini i altres contes", 1923, "Pellini"),
        "20253": ("Raimon Casellas", "Llibre d'històries", 1909, ""),
        "75521": ("Pere Coromines", "Les gràcies de l'Empordà", 1919, "Empordà"),
        "25443": ("Josep Morató", "Arran del cingle", None, "Biel"),
        "72925": ("Miquel dels Sants Oliver", "L'hostal de la Bolla", 1903, "Bolla"),
        "20658": ("Claudi Planas i Font", "En Pere i altres contes", 1919, "Pere Jaumet Jaume"),
        "56856": ("Santiago Rusiñol", "L'auca del senyor Esteve", 1907, "Esteve Ramon Tomaseta Pauleta Ramonet"),
        "14768": ("Joaquim Ruyra", "La parada", 1919, ""),
        "15346": ("Joaquim Ruyra", "Pinya de rosa", 1920, "Ventura Guixer Garet Fineta Jacobè"),
        "15347": ("Joaquim Ruyra", "Pinya de rosa", 1920, ""),
        "23021": ("Marià Vayreda", "Sang nova", 1900, ""),
    },
}

# Things that mark a sentence as fragmentary, archaic or too odd for a flashcard.
BAD_SUBSTRINGS = ["--", "—", "…", "...", "(", ")", "[", "]", ":", ";", "*", "_", "/", "&", "ſ", "=", "|"]
ARCHAIC = {
    "de": re.compile(r"\b(Thür|Thor|thun|thut|that|giebt|seyn|sey|ward|itzt|jetzo|allhier|Muhme|Ohm|Oheim|Thal|Theil|thät|thu|Sonnabend)\b", re.I),
    # Pre-Fabra Catalan: old function words, the article "lo", and enclitics written after a
    # vowel-final word (que'l, no's, si'm), which the require-known check can't see.
    "ca": re.compile(r"(?<![-'’\w])(ab|am|ahont|aon|pera|perque|y|lo|los|aixó|axò|ademés|desde|hasta|pues)\b"
                     r"|\b(que|no|si|ja|com|qui|i|o|ni|a|de|li|se|me|te|ho|hi|la|quan|tu|jo|mai|tot|ara|ne)'[lsmtn]s?\b", re.I),
}

# Fixed word replacements (case-insensitive; capitalisation is kept).
MODERNISE = {
    "de": {
        "daß": "dass", "muß": "muss", "mußt": "musst", "mußte": "musste", "mußten": "mussten",
        "müßte": "müsste", "müßten": "müssten", "wußte": "wusste", "wußten": "wussten",
        "wüßte": "wüsste", "läßt": "lässt", "laß": "lass", "ißt": "isst", "iß": "iss",
        "bißchen": "bisschen", "gewiß": "gewiss",
    },
    # Pre-1952 Spanish accents.
    "es": {
        "á": "a", "é": "e", "ó": "o", "ú": "u", "fué": "fue", "fuí": "fui", "dió": "dio",
        "vió": "vio", "dí": "di", "ví": "vi", "tí": "ti", "pié": "pie", "piés": "pies",
        "hácia": "hacia", "guión": "guion", "truhán": "truhan", "sólo": "solo",
        "éste": "este", "ésta": "esta", "éstos": "estos", "éstas": "estas", "ése": "ese",
        "ésa": "esa", "ésos": "esos", "ésas": "esas", "aquél": "aquel", "aquélla": "aquella",
        "aquéllos": "aquellos", "aquéllas": "aquellas",
    },
}


def strip_gutenberg(text: str) -> str:
    start = re.search(r"\*\*\* ?START OF (THE|THIS) PROJECT GUTENBERG EBOOK.*?\*\*\*", text, re.I)
    if start:
        text = text[start.end():]
    end = re.search(r"\*\*\* ?END OF (THE|THIS) PROJECT GUTENBERG EBOOK", text, re.I)
    if end:
        text = text[: end.start()]
    return text


def paragraphs(text: str):
    text = text.replace("\r", "").replace("﻿", "")
    for para in re.split(r"\n\s*\n", text):
        para = " ".join(line.strip() for line in para.splitlines()).strip()
        para = re.sub(r"^(--|—|–)\s*", "", para)
        para = re.sub(r"_([^_]+)_", r"\1", para)          # _italics_
        if para:
            yield para


def acceptable(s: str, min_words: int, max_words: int, lang: str) -> bool:
    if not s or not starts_properly(s):
        return False
    if s[-1] not in ".!?":
        return False
    if any(b in s for b in BAD_SUBSTRINGS):
        return False
    if re.search(r"\d", s):
        return False
    if s.count('"') not in (0, 2):
        return False
    if s.count(",") > 2:
        return False
    if lang in ARCHAIC and ARCHAIC[lang].search(s):
        return False
    toks = tokens(s)
    if not (min_words <= len(toks) <= max_words):
        return False
    if re.match(r"^[IVXLC]+\.$", s):
        return False
    # Very long words are usually names, compounds or hyphenation debris.
    if any(len(t) > 18 for t in toks):
        return False
    return True


def recase(original: str, res: str) -> str:
    return res[:1].upper() + res[1:] if original[:1].isupper() else res


class Moderniser:
    """Per-language spelling modernisation. modernise(sentence) -> (sentence, ok)."""

    def __init__(self, lang, ranks, pt_lexicon=None, names=(), require_known=False):
        self.lang, self.ranks, self.pt = lang, ranks, pt_lexicon
        self.fixed = MODERNISE.get(lang, {})
        self.names = names
        self.require_known = require_known

    def word(self, w: str, first: bool):
        """-> (modern form, known)"""
        lw = w.lower()
        if self.pt is not None:
            return self.pt.modernise_word(w)
        if lw in self.fixed:
            return recase(w, self.fixed[lw]), True
        if self.lang == "de" and self.ranks is not None:
            # ß after a short vowel became ss in 1996; old th became t. Trust the modern
            # frequency list: switch when the new form is clearly the commoner one.
            for a, b in (("ß", "ss"), ("th", "t"), ("Th", "T")):
                if a in w:
                    alt = w.replace(a, b)
                    if self.ranks.count.get(alt.lower(), 0) > 3 * self.ranks.count.get(lw, 0):
                        w, lw = alt, alt.lower()
        if self.lang == "fr" and self.ranks is not None:
            w, lw = self.fr_spelling(w, lw)
        known = self.ranks is None or self.ranks.known(lw)
        return w, known

    def fr_spelling(self, w: str, lw: str):
        """Pre-1835 French spellings (avoit, enfans, poëte, connoître) -> modern ones, when the
        frequency list says the old form is rare and the new one far commoner."""
        old_n = self.ranks.count.get(lw, 0)
        if old_n >= 500:
            return w, lw
        cands = []
        i = lw.rfind("oi")
        if i >= 0:
            cands.append(lw[:i] + "ai" + lw[i + 2:])
        if lw.endswith(("ans", "ens")):
            cands.append(lw[:-1] + "ts")
        if lw == "tems":
            cands.append("temps")
        if "ë" in lw:
            cands.append(lw.replace("ë", "è"))
        for alt in cands:
            if self.ranks.count.get(alt, 0) > 50 * max(old_n, 1) + 100:
                return recase(w, alt), alt
        return w, lw

    def __call__(self, sent: str):
        ok = True
        first = True

        def rep(m):
            nonlocal ok, first
            w = m.group(0)
            res, known = self.word(w, first)
            exempt = w.lower() in self.names or (not first and w[:1].isupper()) or "-" in w or "'" in w
            if not known and not exempt and (self.require_known or self.pt is not None):
                ok = False
            first = False
            return res

        return WORD.sub(rep, sent), ok


def pooled_books(lang: str):
    books = set()
    for path in (ROOT / "tools" / "pools" / lang).glob("*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                gid = json.loads(line)["source"].get("gutenberg_id")
                if gid:
                    books.add(str(gid))
    return books


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default="de")
    ap.add_argument("--raw-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--books", help="comma-separated Gutenberg ids (default: those not yet in a pool)")
    ap.add_argument("--min-words", type=int, default=5)
    ap.add_argument("--max-words", type=int, default=13)
    ap.add_argument("--max-per-book", type=int, default=300,
                    help="keep at most this many candidates per book, spread over difficulty")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--lexicon", help="Portuguese only: frequency list for tools/pt_modernise.py")
    ap.add_argument("--require-known", action="store_true",
                    help="drop sentences containing words missing from tools/lexicon/<lang>.txt")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    sources = SOURCES[args.lang]
    if args.books:
        books = args.books.split(",")
    else:
        done = pooled_books(args.lang)
        books = [b for b in sources if b not in done]
    print(f"books: {', '.join(books)}", file=sys.stderr)
    names = {n.lower() for b in books for n in sources[b][3].split()}
    ranks = load_ranks(args.lang)
    pt_lexicon = None
    if args.lexicon:
        from pt_modernise import Lexicon
        pt_lexicon = Lexicon(args.lexicon)
    modernise = Moderniser(args.lang, ranks, pt_lexicon, names, args.require_known)

    # Pass 1: collect sentences per book and corpus word frequencies.
    sentences = []  # (book_id, sentence)
    freq = collections.Counter()
    books_with_word = collections.defaultdict(set)
    for book_id in books:
        path = Path(args.raw_dir) / f"{book_id}.txt"
        if not path.exists():
            print(f"missing {path}", file=sys.stderr)
            continue
        text = strip_gutenberg(path.read_text(encoding="utf-8", errors="replace"))
        seen = set()
        for para in paragraphs(text):
            for sent in split_sentences(para, args.lang):
                sent, ok = modernise(clean(sent))
                for t in tokens(sent):
                    lt = t.lower()
                    freq[lt] += 1
                    books_with_word[lt].add(book_id)
                if ok and acceptable(sent, args.min_words, args.max_words, args.lang) and sent not in seen:
                    seen.add(sent)
                    sentences.append((book_id, sent))

    rank = ranks if ranks is not None else (lambda w: 1)

    def blank_candidates(sent):
        out = []
        for i, t in enumerate(tokens(sent)):
            part = blankable_part(t, args.lang)
            if not part or len(part) < 3:
                continue
            lt = part.lower()
            if lt in names:
                continue
            # Capitalised in mid-sentence: only if it is a German noun found in other books too.
            if i > 0 and part[0].isupper() and (args.lang != "de" or len(books_with_word[lt]) < 2):
                continue
            if freq[lt] < 3:
                continue
            if rank(part) <= 60:   # blanking "und"/"der" teaches little
                continue
            if ranks is not None and not ranks.known(lt, 10):
                continue
            out.append((i, part))
        return out

    per_book = collections.defaultdict(list)
    counters = collections.Counter()
    for book_id, sent in sentences:
        counters[book_id] += 1
        cands = blank_candidates(sent)
        if not cands:
            continue
        weights = []
        for i, t in cands:
            w = 1.0 if rank(t) <= 4000 else 0.4
            if i == 0:
                w *= 0.3
            weights.append(w)
        i, t = rng.choices(cands, weights=weights, k=1)[0]
        author, title, year, _ = sources[book_id]
        per_book[book_id].append({
            "id": f"{args.lang}-{book_id}-{counters[book_id]:05d}",
            "lang": args.lang,
            "kind": "literature",
            "text": sent,
            "blank": t,
            "source": {"author": author, "title": title, "year": year, "gutenberg_id": int(book_id)},
            "difficulty": difficulty(sent, t, ranks) if ranks else 0,
        })

    cards = []
    for book_id, group in per_book.items():
        group.sort(key=lambda c: c["difficulty"])
        if len(group) > args.max_per_book:
            step = len(group) / args.max_per_book
            group = [group[int(k * step)] for k in range(args.max_per_book)]
        cards += group
    cards.sort(key=lambda c: c["difficulty"])
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "a" if out.exists() else "w", encoding="utf-8") as f:
        for c in cards:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    by_book = collections.Counter(c["source"]["title"] for c in cards)
    print(f"{len(cards)} candidate sentences appended to {args.out}", file=sys.stderr)
    for t, n in by_book.most_common():
        print(f"  {n:5d}  {t}", file=sys.stderr)


if __name__ == "__main__":
    main()
