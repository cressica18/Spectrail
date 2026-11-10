#!/usr/bin/env python3
import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

out_path = os.environ.get("SPECTRAIL_RESULTS_PATH", "/out/results.json")
os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

results_data = {
    "executed": True,
    "total": 0,
    "passed": 0,
    "failed": 0,
    "errors": 0,
    "skipped": 0,
    "items": [],
    "collection_errors": [],
}

# Look for surefire reports
surefire_dirs = [Path('/work/target/surefire-reports'), Path('/work/build/test-results/test')]
found = False
for sdir in surefire_dirs:
    if sdir.exists():
        for xml_file in sdir.glob('*.xml'):
            try:
                tree = ET.parse(xml_file)
                root = tree.getroot()
                # JUnit XML format
                for testcase in root.iter('testcase'):
                    found = True
                    name = testcase.attrib.get('classname', '') + '::' + testcase.attrib.get('name', '')
                    failures = testcase.findall('failure')
                    errors = testcase.findall('error')
                    skipped = testcase.findall('skipped')
                    if skipped:
                        outcome = 'skipped'
                        results_data['skipped'] += 1
                    elif failures:
                        outcome = 'failed'
                        results_data['failed'] += 1
                        item = {'nodeid': name, 'outcome': outcome, 'phase': 'call', 'duration': float(testcase.attrib.get('time', 0))}
                        item['is_assertion_failure'] = True
                        item['exc_type'] = 'AssertionError'
                        if failures:
                            msg = failures[0].attrib.get('message', '') or failures[0].text or ''
                            item['message_tail'] = str(msg)[:400]
                        results_data['items'].append(item)
                    elif errors:
                        outcome = 'error'
                        results_data['errors'] += 1
                        item = {'nodeid': name, 'outcome': outcome, 'phase': 'call', 'duration': float(testcase.attrib.get('time', 0))}
                        item['exc_type'] = 'Exception'
                        if errors:
                            msg = errors[0].attrib.get('message', '') or errors[0].text or ''
                            item['message_tail'] = str(msg)[:400]
                        results_data['items'].append(item)
                    else:
                        outcome = 'passed'
                        results_data['passed'] += 1
                        results_data['items'].append({'nodeid': name, 'outcome': outcome, 'phase': 'call', 'duration': float(testcase.attrib.get('time', 0))})
                results_data['total'] += len(list(root.iter('testcase')))
            except Exception as e:
                print(f"Error parsing {xml_file}: {e}", file=sys.stderr)

if not found:
    # Check if tests ran but no reports found
    results_data['executed'] = False
    results_data['error_code'] = 'NO_REPORTS'
    results_data['raw_error'] = 'No test reports found'

results_data['total'] = len(results_data['items']) if results_data['items'] else results_data['total']
with open(out_path, "w") as f:
    json.dump(results_data, f, indent=2)
