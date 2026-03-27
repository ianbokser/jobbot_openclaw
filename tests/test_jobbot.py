import json
import subprocess
import unittest

APP = ['python3', '/jobbot/app/jobbot.py']

def run(*args):
    return subprocess.run(APP + list(args), capture_output=True, text=True, check=True)

class JobBotTests(unittest.TestCase):
    def test_init_and_status(self):
        run('init-app')
        out = run('status', '--user', 'testuser').stdout
        data = json.loads(out)
        self.assertIn('db', data)

    def test_offer_and_queue(self):
        run('add-offer', '--user', 'testuser', '--title', 'Backend Python', '--company', 'Acme', '--description', 'python sql remoto junior')
        out = run('build-review-queue', '--user', 'testuser', '--limit', '5').stdout
        data = json.loads(out)
        self.assertIn('items', data)

if __name__ == '__main__':
    unittest.main()
