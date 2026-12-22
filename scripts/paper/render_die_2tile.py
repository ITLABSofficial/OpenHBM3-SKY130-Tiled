# High-resolution layout render of the assembled 2-tile (36 KB) SKY130 DRAM chip:
#   klayout -zz -rd gds=build/chip_2tile_v8b_tapeout/open_hbm3_dram_chip_2tile.gds \
#           -rd out=docs/paper/figures/fig2_die_2tile_raw.png \
#           -r scripts/paper/render_die_2tile.py
import os
import pya

R = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
gds = globals().get('gds') or os.path.join(R, 'build', 'chip_2tile_v8b_tapeout', 'open_hbm3_dram_chip_2tile.gds')
out = globals().get('out') or os.path.join(R, 'docs', 'paper', 'figures', 'fig2_die_2tile_raw.png')
os.makedirs(os.path.dirname(out), exist_ok=True)

lv = pya.LayoutView()
lv.set_config('background-color', '#ffffff')
lv.set_config('grid-visible', 'false')
lv.set_config('text-visible', 'false')
lv.load_layout(gds, True)
lv.load_layer_props(os.path.join(R, 'synth', 'sky130', 'klayout', 'sky130hd.lyp'))

# Show routing metals (met1..met5), pads (76/20), nwell (64/20), poly (66/20); hide CMP fill layers
keep = {(68, 20), (69, 20), (70, 20), (71, 20), (72, 20), (76, 20), (64, 20), (66, 20)}
it = lv.begin_layers()
while not it.at_end():
    lp = it.current()
    if lp.source_layer >= 0:
        lp.visible = (lp.source_layer, lp.source_datatype) in keep
        lv.set_layer_properties(it, lp)
    it.next()

lv.max_hier()
lv.zoom_fit()
# Aspect ratio 4480 x 5760 um -> 0.7778 -> 2100 x 2700 px crisp high-res render
lv.save_image(out, 2100, 2700)
print('wrote', out)
