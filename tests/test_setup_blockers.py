"""New configuration never grants control before all required settings."""
from copy import deepcopy
import unittest
from test_g11_schedule import SCHEDULE, harness, confirm
from test_runtime import Harness
from test_tariff_runtime import options

PROFILES=("tauron_g11_2026","tauron_g12_2026","tauron_g12w_2026","tauron_g13_2026")

class ConfigurationGate(unittest.IsolatedAsyncioTestCase):
    async def test_unconfigured_g11_does_not_change_any_deye_register(self):
        h=harness(schedule=None); h.co._options["_tariff_save_id"]="first-install"
        clocks=["00:00:00","03:15:00","08:10:00","12:30:00","17:10:00","23:15:00"]
        for i,c in enumerate(clocks,1):
            h.set(f"tou_time_{i}",c); h.set(f"tou_soc_{i}",55+i,"%"); h.set(f"tou_gc_{i}","on" if i%2 else "off")
        h.set("grid_current_number",73,"A")
        baseline={key:state.state for key,state in h.states.items()}
        verdict=await h.co.async_prepare_activation()
        self.assertEqual(verdict["reason"],"configuration_g11_schedule")
        self.assertFalse(verdict["ready"])
        await h.co.async_record_activation_block(verdict["reason"],activation_guard=lambda:True,initial_authorized=True)
        self.assertTrue(h.co.auto_resume_requested)
        for _ in range(3):await h.tick();h.advance(60)
        with self.assertRaisesRegex(ValueError,"Harmonogram G11"):
            await h.co.async_set_mode("active")
        self.assertEqual(h.co.mode,"shadow")
        self.assertEqual(h.calls,[])
        self.assertEqual({key:state.state for key,state in h.states.items()},baseline)
        self.assertIn("Harmonogram G11"," ".join(h.co.data["configuration_blockers"]))
        # Preserve current Deye settings during local parameter entry too.
        await h.co.async_set_option("min_soc_percent",20)
        self.assertEqual(h.calls,[])
        self.assertEqual(h.co._state("battery_low_soc").state,"10")
        await h.co.async_save_g11_schedule(SCHEDULE)
        self.assertEqual(h.calls,[])
        self.assertTrue((await h.co.async_prepare_activation())["ready"])
        await h.co.async_set_mode("active",activation_guard=lambda:True)
        for _ in range(10):
            await h.tick();h.advance(65)
            if h.co._g11_schedule_status(h.now)["confirmed"]:break
        self.assertTrue(h.co._g11_schedule_status(h.now)["confirmed"])
        self.assertEqual(h.co.data["configuration_blockers"],[])

    async def test_all_tariffs_block_missing_capacity_and_preserve_registers(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                h=harness(schedule=SCHEDULE if profile==PROFILES[0] else None,profile=profile)
                h.co._options["capacity_kwh"]=0
                h.set("grid_current_number",73,"A")
                before={key:state.state for key,state in h.states.items()}
                verdict=await h.co.async_prepare_activation()
                self.assertEqual(verdict["reason"],"configuration_parameters")
                with self.assertRaisesRegex(ValueError,"Pojemność magazynu"):
                    await h.co.async_set_mode("active")
                await h.tick()
                self.assertIn("Pojemność magazynu"," ".join(h.co.data["configuration_blockers"]))
                self.assertEqual(h.calls,[])
                self.assertEqual({key:state.state for key,state in h.states.items()},before)

    async def test_missing_essential_source_shown_and_blocks_all_tariffs(self):
        for profile in PROFILES:
            h=harness(schedule=SCHEDULE if profile==PROFILES[0] else None,profile=profile)
            h.co._options["_tariff_save_id"]="first-install"
            del h.states[h.co._sources["voltage"]]
            self.assertFalse((await h.co.async_prepare_activation())["ready"])
            with self.assertRaises(ValueError):await h.co.async_set_mode("active")
            await h.tick()
            self.assertIn("napięcie magazynu"," ".join(h.co.data["configuration_blockers"]))
            await h.co.async_set_option("min_soc_percent",15)
            self.assertEqual(h.calls,[])

    async def test_pv_required_for_time_of_use_but_optional_for_g11(self):
        for profile in PROFILES:
            h=harness(schedule=SCHEDULE if profile==PROFILES[0] else None,profile=profile)
            h.co._options["pv_peak_kwp"]=None
            verdict=await h.co.async_prepare_activation()
            self.assertEqual(verdict["ready"],profile==PROFILES[0])
            self.assertEqual(h.calls,[])
            if profile!=PROFILES[0]:
                self.assertEqual(verdict["reason"],"configuration_pv_capacity")
                await h.tick()
                self.assertIn("Zainstalowana moc PV"," ".join(h.co.data["configuration_blockers"]))

    async def test_restored_g11_without_table_is_observation_write_free(self):
        h=harness(schedule=None);h.store.saved={"mode":"active"}
        await h.co.async_initialize();await h.tick()
        self.assertEqual(h.co.mode,"shadow")
        self.assertTrue(h.co.auto_resume_requested)
        self.assertEqual(h.calls,[])

    async def test_user_stop_cancels_pending_initial_intent(self):
        h=harness(schedule=None)
        await h.co.async_record_activation_block("configuration_g11_schedule",activation_guard=lambda:True,initial_authorized=True)
        self.assertTrue(h.co.auto_resume_requested)
        await h.co.async_set_mode("shadow")
        await h.co.async_save_g11_schedule(SCHEDULE)
        self.assertFalse(h.co.auto_resume_requested)
        self.assertEqual(h.calls,[])


    async def test_initial_intent_survives_incomplete_source_and_local_topology_save(self):
        h=harness(profile="tauron_g13_2026",schedule=None)
        h.co._options["_tariff_save_id"]="first-install"
        h.set("work_mode","Zero Export To Load",attributes={"options":["Zero Export To Load","Zero Export To CT"]})
        await h.co.async_record_initial_activation_pending(activation_guard=lambda:True)
        self.assertTrue(h.co.auto_resume_requested)
        await h.co.async_set_option("topology","load_with_external_ct")
        self.assertEqual(h.entry.options["topology"],"load_with_external_ct")
        self.assertEqual(h.co._state("work_mode").state,"Zero Export To Load")
        self.assertEqual(h.calls,[])
        del h.states[h.co._sources["ct_grid_power"]]
        self.assertFalse((await h.co.async_prepare_activation())["ready"])
        await h.tick()
        self.assertIn("przyłącza CT"," ".join(h.co.data["configuration_blockers"]))
        self.assertEqual(h.calls,[])
