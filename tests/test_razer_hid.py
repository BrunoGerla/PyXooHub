import unittest
from unittest.mock import patch
from providers.mouse_battery.razer_hid import request, decode, query, RazerHidProvider


class ProtocolTests(unittest.TestCase):
    def response(self, level):
        packet = bytearray(request(0x80, 0x3F))
        packet[0] = 2
        packet[9] = level
        packet[88] ^= level
        return packet

    def test_levels_and_prefix(self):
        for level in (0, 128, 255):
            packet = self.response(level)
            self.assertEqual(decode(packet, 0x80, 0x3F), level)
            self.assertEqual(decode(b'\0' + packet, 0x80, 0x3F), level)

    def test_reject_invalid(self):
        for packet in (b'', bytes(90), self.response(3)[:-1]):
            with self.assertRaises(ValueError):
                decode(packet, 0x80, 0x3F)
        with self.assertRaises(ValueError):
            decode(self.response(4), 0x84, 0x3F)

    def test_busy_retries(self):
        from unittest.mock import Mock
        device = Mock()
        packet = self.response(5)
        packet[0] = 1
        device.get_feature_report.return_value = packet
        with patch('providers.mouse_battery.razer_hid.time.sleep'):
            with self.assertRaises(BlockingIOError):
                query(device, 0x80, 0x3F)
        self.assertEqual(device.send_feature_report.call_count, 4)

    def test_close(self):
        provider = RazerHidProvider()
        provider.close()
        provider.close()
        self.assertFalse(provider.update(1))


if __name__ == '__main__':
    unittest.main()
