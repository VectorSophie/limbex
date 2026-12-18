extends SceneTree
# Every exported skeleton with the atlas of its own name, as a .tres would pair them.
func _init():
	var f = FileAccess.open("res://roster.txt", FileAccess.READ)
	var ok = 0
	var bad = 0
	while not f.eof_reached():
		var skel_path = f.get_line().strip_edges()
		if skel_path == "":
			continue
		var data = SpineSkeletonDataResource.new()
		data.atlas_res = load(skel_path.get_basename() + ".atlas")
		data.skeleton_file_res = load(skel_path)
		if data.is_skeleton_data_loaded() and data.get_animations().size() > 0:
			ok += 1
		else:
			bad += 1
			print("FAIL ", skel_path)
	print("ROSTER loaded ", ok, " failed ", bad)
	quit()
