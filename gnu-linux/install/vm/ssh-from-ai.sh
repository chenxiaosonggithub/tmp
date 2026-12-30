ssh_cmd="ssh -t -p 55555 chenxiaosong@localhost"
script_dir=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
source "$script_dir/../common-ssh.sh"

case "$1" in
1)
	do_tmux ai-build non_root_docker
	;;
2)
	do_tmux qemu99
	;;
3)
	do_tmux qemu98
	;;
4)
	do_tmux qemu97
	;;
*)
	do_tmux "$@"
	;;
esac
