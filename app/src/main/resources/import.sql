-- Fictional seed data for the Fleet Readiness sample app, as production control sees it at 29 NOV 26 0700 local.
-- Units, tail numbers, part, serial, document and work order numbers are all made up.
-- They follow the DEMO / NOTIONAL convention so nobody mistakes them for real records.

INSERT INTO aircraft (id, tail_number, aircraft_type, unit, status, status_since, remarks, maintenance_lock) VALUES
(1,  'NX-101', 'NX-1 utility helicopter (notional)', 'A Co, 9-99 AVN (NOTIONAL)', 'FMC',  '2026-11-14', 'Deferred cargo hook indicator lens', 'NONE'),
(2,  'NX-102', 'NX-1 utility helicopter (notional)', 'A Co, 9-99 AVN (NOTIONAL)', 'FMC',  '2026-11-10', NULL, 'NONE'),
(3,  'NX-103', 'NX-1 utility helicopter (notional)', 'A Co, 9-99 AVN (NOTIONAL)', 'FMC',  '2026-10-06', NULL, 'NONE'),
(4,  'NX-104', 'NX-1 utility helicopter (notional)', 'A Co, 9-99 AVN (NOTIONAL)', 'NMCS', '2026-11-21', 'No. 1 hydraulic pump', 'NONE'),
(5,  'NX-105', 'NX-1 utility helicopter (notional)', 'A Co, 9-99 AVN (NOTIONAL)', 'NMCM', '2026-11-21', 'No. 1 engine chip light, in work', 'ENGINE_TEARDOWN'),
(6,  'NX-106', 'NX-1 utility helicopter (notional)', 'A Co, 9-99 AVN (NOTIONAL)', 'FMC',  '2026-11-15', NULL, 'NONE'),
(7,  'NX-107', 'NX-1 utility helicopter (notional)', 'B Co, 9-99 AVN (NOTIONAL)', 'NMCS', '2026-11-26', 'Tail rotor gearbox', 'NONE'),
(8,  'NX-108', 'NX-1 utility helicopter (notional)', 'B Co, 9-99 AVN (NOTIONAL)', 'FMC',  '2026-11-20', NULL, 'NONE'),
(9,  'NX-109', 'NX-1 utility helicopter (notional)', 'B Co, 9-99 AVN (NOTIONAL)', 'NMCM', '2026-11-25', 'Phase inspection, due out 08 DEC', 'PHASE'),
(10, 'NX-110', 'NX-1 utility helicopter (notional)', 'B Co, 9-99 AVN (NOTIONAL)', 'PMC',  '2026-11-22', 'Radio 2 static on transmit', 'NONE'),
(11, 'NX-111', 'NX-1 utility helicopter (notional)', 'B Co, 9-99 AVN (NOTIONAL)', 'NMCS', '2026-11-24', 'Starter generator', 'NONE'),
(12, 'NX-112', 'NX-1 utility helicopter (notional)', 'B Co, 9-99 AVN (NOTIONAL)', 'FMC',  '2026-11-28', 'Cabin heater slow (open, not grounding)', 'NONE');

INSERT INTO work_order (id, work_order_number, tail_number, aircraft_system, discrepancy, shop, priority, status, opened_on, part_number, part_nomenclature, requisition_number, parts_expected_on, zone) VALUES
(1, 'WO-DEMO-0131', 'NX-105', 'Engine',        'Chip light, No. 1 engine. Chip detector removed for analysis.', 'Powerplant', 1, 'IN_WORK', '2026-11-21', NULL, NULL, NULL, NULL, 'No. 1 engine'),
(2, 'WO-DEMO-0140', 'NX-109', 'Airframe',      'Scheduled phase inspection.', 'Phase team', 2, 'IN_WORK', '2026-11-25', NULL, NULL, NULL, NULL, 'Cabin'),
(3, 'WO-DEMO-0142', 'NX-104', 'Hydraulics',    'No. 1 hydraulic pump output low; pressure fluctuates under load.', 'Hydraulics', 1, 'AWAITING_PARTS', '2026-11-21', 'DEMO-PN-2041', 'Hydraulic pump, engine driven', 'DEMO-DOC-0401', '2026-12-18', 'No. 1 engine'),
(4, 'WO-DEMO-0145', 'NX-111', 'Electrical',    'Starter generator drops offline above 80 percent load.', 'Electrical', 1, 'AWAITING_PARTS', '2026-11-24', 'DEMO-PN-3307', 'Starter generator', 'DEMO-DOC-0405', '2026-12-11', 'No. 1 engine'),
(5, 'WO-DEMO-0147', 'NX-107', 'Drive train',   'Tail rotor gearbox chip light; metal on chip detector. Gearbox replacement required.', 'Powerplant', 1, 'AWAITING_PARTS', '2026-11-26', 'DEMO-PN-1420', 'Tail rotor gearbox', 'DEMO-DOC-0398', NULL, 'Tail rotor'),
(6, 'WO-DEMO-0149', 'NX-101', 'Cargo',         'Cargo hook load indicator lens cracked. Deferred; aircraft remains mission capable.', 'Airframe', 3, 'AWAITING_PARTS', '2026-10-24', 'DEMO-PN-6102', 'Indicator lens', 'DEMO-DOC-0419', '2026-12-04', 'Cargo hook'),
(7, 'WO-DEMO-0150', 'NX-110', 'Avionics',      'Radio 2 static on transmit.', 'Avionics', 2, 'OPEN', '2026-11-22', NULL, NULL, NULL, NULL, 'Cockpit'),
(8, 'WO-DEMO-0146', 'NX-112', 'Environmental', 'Cabin heater slow to reach temperature.', 'Airframe', 3, 'OPEN', '2026-11-24', NULL, NULL, NULL, NULL, 'Cabin');

-- Serial-numbered components the unit tracks on each aircraft: the engine-driven hydraulic pump and the starter generator.
-- NX-104's pump and NX-111's starter generator are the faulty ones their work orders are waiting to replace.
-- remaining_life_tenths encodes remaining flight hours before overhaul in tenths of an hour (150 = 15.0 hr).
INSERT INTO installed_component (id, tail_number, part_number, part_nomenclature, serial_number, serviceable, installed_on, remaining_life_tenths) VALUES
(1,  'NX-101', 'DEMO-PN-2041', 'Hydraulic pump, engine driven', 'DEMO-SN-0061', TRUE,  '2026-03-02', 840),
(2,  'NX-101', 'DEMO-PN-3307', 'Starter generator',             'DEMO-SN-0111', TRUE,  '2026-01-19', 720),
(3,  'NX-102', 'DEMO-PN-2041', 'Hydraulic pump, engine driven', 'DEMO-SN-0062', TRUE,  '2026-04-14', 910),
(4,  'NX-102', 'DEMO-PN-3307', 'Starter generator',             'DEMO-SN-0150', TRUE,  '2026-06-08', 960),
(5,  'NX-103', 'DEMO-PN-2041', 'Hydraulic pump, engine driven', 'DEMO-SN-0063', TRUE,  '2026-02-23', 780),
(6,  'NX-103', 'DEMO-PN-3307', 'Starter generator',             'DEMO-SN-0113', TRUE,  '2026-05-11', 830),
(7,  'NX-104', 'DEMO-PN-2041', 'Hydraulic pump, engine driven', 'DEMO-SN-0064', FALSE, '2025-12-15', 0),
(8,  'NX-104', 'DEMO-PN-3307', 'Starter generator',             'DEMO-SN-0114', TRUE,  '2026-07-20', 490),
(9,  'NX-105', 'DEMO-PN-2041', 'Hydraulic pump, engine driven', 'DEMO-SN-0065', TRUE,  '2026-01-26', 620),
(10, 'NX-105', 'DEMO-PN-3307', 'Starter generator',             'DEMO-SN-0115', TRUE,  '2026-03-30', 540),
(11, 'NX-106', 'DEMO-PN-2041', 'Hydraulic pump, engine driven', 'DEMO-SN-0066', TRUE,  '2026-05-04', 880),
(12, 'NX-106', 'DEMO-PN-3307', 'Starter generator',             'DEMO-SN-0161', TRUE,  '2026-08-17', 1020),
(13, 'NX-107', 'DEMO-PN-2041', 'Hydraulic pump, engine driven', 'DEMO-SN-0071', TRUE,  '2026-06-22', 640),
(14, 'NX-107', 'DEMO-PN-3307', 'Starter generator',             'DEMO-SN-0119', TRUE,  '2026-04-06', 580),
(15, 'NX-108', 'DEMO-PN-2041', 'Hydraulic pump, engine driven', 'DEMO-SN-0088', TRUE,  '2026-09-14', 1100),
(16, 'NX-108', 'DEMO-PN-3307', 'Starter generator',             'DEMO-SN-0142', TRUE,  '2026-02-09', 690),
(17, 'NX-109', 'DEMO-PN-2041', 'Hydraulic pump, engine driven', 'DEMO-SN-0069', TRUE,  '2026-07-06', 380),
(18, 'NX-109', 'DEMO-PN-3307', 'Starter generator',             'DEMO-SN-0117', TRUE,  '2026-05-25', 450),
(19, 'NX-110', 'DEMO-PN-2041', 'Hydraulic pump, engine driven', 'DEMO-SN-0093', TRUE,  '2026-10-12', 150),
(20, 'NX-110', 'DEMO-PN-3307', 'Starter generator',             'DEMO-SN-0118', TRUE,  '2026-06-29', 420),
(21, 'NX-111', 'DEMO-PN-2041', 'Hydraulic pump, engine driven', 'DEMO-SN-0070', TRUE,  '2026-08-03', 510),
(22, 'NX-111', 'DEMO-PN-3307', 'Starter generator',             'DEMO-SN-0120', FALSE, '2025-11-17', 0),
(23, 'NX-112', 'DEMO-PN-2041', 'Hydraulic pump, engine driven', 'DEMO-SN-0072', TRUE,  '2026-09-28', 1150),
(24, 'NX-112', 'DEMO-PN-3307', 'Starter generator',             'DEMO-SN-0121', TRUE,  '2026-10-19', 1200);
