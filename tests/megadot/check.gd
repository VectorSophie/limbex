extends SceneTree
# Build SpineSkeletonDataResource from (atlas, skeleton) pairs the way a .tres does, report load errors and animations.
func _init():
	var pairs = [
		["res://data/hanafuda_ishmael.atlas", "res://data/hanafuda_ishmael.skel", "illustration + its own atlas"],
		["res://data/hanafuda_ishmael_idle.atlas", "res://data/hanafuda_ishmael_idle.skel", "SD idle + its own atlas"],
		["res://data/hanafuda_ishmael_idle.atlas", "res://data/hanafuda_ishmael.skel", "illustration + idle atlas (the reported setup)"],
	]
	print("spine classes: ", ClassDB.class_exists("SpineSkeletonDataResource"), " ", ClassDB.class_exists("SpineSprite"))
	for p in pairs:
		var atlas = load(p[0])
		var skel = load(p[1])
		var data = SpineSkeletonDataResource.new()
		data.atlas_res = atlas
		data.skeleton_file_res = skel
		var ok = data.is_skeleton_data_loaded()
		var anims = []
		if ok:
			for a in data.get_animations():
				anims.append(a.get_name())
		print("RESULT ", p[2], ": loaded=", ok, " animations=", anims)
	quit()
